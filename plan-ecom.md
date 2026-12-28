# Ecom (Payment Gateway Fees) Reconciliation — Implementation Plan

**Scope:** the `ecom` category. FastAPI backend, Excel uploads, Excel report.
**Status:** draft. Sections marked **OPEN** wait on the client; everything else is confirmed.
**To be implemented** as version 1 of ecom's configuration (`backend/app/config_model/seed_ecom.py`),
run by the generic runner, like Food.

---

## 1. Business model

Customers pay us by card through our payment gateway. The acquiring bank settles each card
transaction to us less a **commission**, plus **15% VAT on that commission**. That commission and
its VAT are a **direct expense** of ours.

Our gateway records, for every payment, the commission it expects the bank to charge. The bank's
merchant statement shows what it actually charged. Reconciliation proves the two agree,
transaction by transaction, and that what the bank charged is the agreed rate.

This category has never been reconciled before; there is no worked reconciliation to compare to.

---

## 2. Inputs

Two Excel files per run, both required. They must cover the **same dates**, and the statement must
cover **every terminal** (confirmed with the client).

### 2.1 Bank merchant statement — one row per card transaction

Sheet `ECOMM Statement`. A title in row 2; the header in row 4, starting at column B.

| Column | Type | Use |
|---|---|---|
| `TR_ARF` | id | **Join key: the RRN.** 12 digits. |
| `LOCALDATE` | date (`dd/mm/yyyy`) | Transaction date; the run's period |
| `TIME` | text | display |
| `TXNTYPE` | text | `Purchase` or `Refund` |
| `SCHEME` | text | `VISA`, `MasterCard`, `Mada`: picks the rate |
| `AMOUNT` | money | Transaction amount; negative on a refund |
| `TR_COM` | money | **Commission charged.** Negative on a purchase (a charge) |
| `TR_VAT` | money | VAT on the commission, same sign as `TR_COM` |
| `TOTAL_AMOUNT` | money | Net settled: `AMOUNT + TR_COM + TR_VAT` on a purchase |
| `TR_ACQUIRER_DATA` | text | Gateway reference; `card_verification_…` marks a card check |
| `TERMINAL_ID`, `MERCHANT_ID`, `MERCHANT_NAME` | text | display |
| `CARDMASKED`, `AUTHNUM`, `ARN`, `POSTING_DATE`, `CHANNEL`, `SECURE` | text | display |

Fingerprint: `TR_ARF`, `TR_COM`, `TR_VAT`, `TXNTYPE`, `SCHEME`.

**Parsing traps**

- `MERCHANT_NAME` ends in a non-breaking space; `ARN` is `" "` on Mada rows. Strip before use.
- On a **refund**, `TR_COM` and `TR_VAT` are **positive** although they are still a charge:
  `TOTAL_AMOUNT = |AMOUNT| − TR_COM − TR_VAT` (a Visa refund of 7.72 settles 6.57). Fees are
  therefore read as `ABS(TR_COM)` and `ABS(TR_VAT)` on every row.

### 2.2 Gateway commission report — one row per payment

Sheet `Sheet1`. Header in row 1.

| Column | Type | Use |
|---|---|---|
| `RRN Number` | id | **Join key.** `-` on Tamara payments |
| `Reference ID`, `Order ID` | id | display |
| `Transaction ID` | text | Gateway id (`pay_…`; `act_…` on a refund) |
| `Order Type` | text | Food, Wallet Top up, Gift Card, Top Up, Ecom Orders, Evoucher |
| `Payment Type` | text | `Card`, `Apple Pay`, `Tamara` |
| `Card Type` | text | Visa, Mastercard (case varies) |
| `Total Amount` | money | Payment amount; negative on a refund |
| `Commission` | money | **Expected commission, before VAT** |
| `Payment Date` | date | The run's period |
| `Payment Time`, `Customer`, `Mobile Number`, `Currency` | text | display |

Fingerprint: `RRN Number`, `Commission`, `Total Amount`, `Transaction ID`.

**Parsing traps**

- One RRN can appear twice: a payment and its refund (`632248615904`: +35.20 and −35.20).
- `Card Type` is `Visa` / `VISA`, `Mastercard` / `MASTERCARD`: compare case-insensitively.

---

## 3. Business rules

### 3.1 Rates (confirmed)

| Scheme | Commission | Parameter |
|---|---|---|
| Visa, Mastercard purchase | 1.9% of the amount + 0.30 SAR | `card_rate` = 0.019, `card_fixed` = 0.30 |
| Mada purchase | 0.85% of the amount | `mada_rate` = 0.0085 |
| VAT on any commission | 15% | `vat_rate` = 0.15 |

Each is rounded to 2 dp, half up. On the sample statement every one of the 105 purchases fits
these rules exactly, and every VAT is exactly 15% of its commission.

Refunds, as the sample shows them (to be confirmed with §3.6):

| Scheme | Refund fee |
|---|---|
| Visa, Mastercard | 1.00 SAR flat + 0.15 VAT (`card_refund_fee`) |
| Mada | none |

### 3.2 Matching

Statement rows and gateway rows are paired on **RRN** (`TR_ARF` = `RRN Number`), as text, with
any trailing `.0` removed.

- A payment and its refund under one RRN are two transactions. They pair by RRN **and** type
  (purchase with purchase, refund with refund), using the sign of the amount on the gateway side.
- A gateway row whose RRN is `-` is not a card payment and never pairs (see §3.5).

### 3.3 Checks on a matched pair

| # | Check | Tolerance |
|---|---|---|
| C1 | Statement `AMOUNT` = gateway `Total Amount` | 0.01 |
| C2 | Statement `ABS(TR_COM)` = gateway `Commission` (**VAT excluded**) | 0.01 |

A pair that passes both is **Matched**; otherwise **Fee mismatch** or **Amount mismatch**.

### 3.4 Checks on every statement row

| # | Check | Tolerance |
|---|---|---|
| R1 | `ABS(TR_COM)` = the contract commission for its scheme and type (§3.1) | 0.01 |
| R2 | `ABS(TR_VAT)` = `ABS(TR_COM)` × 15% | 0.01 |

These hold whether or not the row matched: they are how an overcharge shows up even on a
transaction our gateway never recorded.

### 3.5 One-sided rows

| Case | Verdict |
|---|---|
| RRN on the statement only | **Not in gateway**: charged by the bank, not recorded by us |
| RRN in the gateway only (card payment) | **Not on statement**: recorded by us, not charged |
| Gateway row with no RRN (`-`) | **OPEN**: see §3.5.1 |

#### 3.5.1 Tamara — **OPEN**

Tamara payments (22 in the sample, 93.47 SAR commission) have no RRN and never reach the bank
statement. Either they are left out of this reconciliation (listed on their own, not as
exceptions), or Tamara's settlement report becomes a third, optional upload.

### 3.6 Card checks and refund fees — **OPEN**

The statement carries **card verification** pairs: a 1.00 SAR purchase and its 1.00 SAR refund,
marked `card_verification_…` in `TR_ACQUIRER_DATA`. Each costs 0.32 + 0.05 + 1.00 + 0.15 = 1.52 SAR.
The sample has 14 pairs, 21.28 SAR, none of them in the gateway report. Likewise every Visa refund
costs 1.15 SAR that the gateway does not record.

Proposed: list them under their own verdict (**Card check**, **Refund fee**) with an `info`
exception each, and total them on the Dashboard as a separate expense line, so they are neither
lost nor reported as breaks. Waiting on the client.

### 3.7 Rounding

Every fee is compared at 2 dp. Totals are summed unrounded and rounded once, when reported.

---

## 4. Exceptions

| Code | Severity | Raised when |
|---|---|---|
| `FEE_MISMATCH` | high | C2 fails: the bank's commission differs from the gateway's |
| `AMOUNT_MISMATCH` | high | C1 fails |
| `FEE_OFF_CONTRACT` | high | R1 fails: the bank charged other than the agreed rate |
| `VAT_MISMATCH` | medium | R2 fails |
| `NOT_IN_GATEWAY` | medium | A statement RRN with no gateway row |
| `NOT_ON_STATEMENT` | medium | A gateway card RRN with no statement row |
| `CARD_CHECK_FEE` | info | A card-verification transaction (pending §3.6) |
| `REFUND_FEE` | info | A refund fee the gateway does not record (pending §3.6) |

---

## 5. Figures (Dashboard)

- Transactions: on the statement, in the gateway, matched, statement only, gateway only.
- Commission: charged by the bank, expected by the gateway (matched only), difference.
- VAT charged by the bank.
- **Total bank fees (commission + VAT): the expense.**
- Card-check and refund fees (pending §3.6).
- By scheme: count, amount, commission, VAT.

History line: matched transactions counted, the rest not counted; the "net payable" figure is the
total bank fees.

---

## 6. Report

The same tabs every category has: Dashboard, Transactions (one row per pair: both sides' amount and
commission, the contract fee, each check, the verdict), Exceptions, and copies of the two uploads.

---

## 7. How it is built

Configuration only; no engine change.

- `seed_ecom.py`: the two uploads (§2), the parameters (§3.1), the **pair** builder on RRN (§3.2),
  the status rules and checks (§3.3–3.6), the exceptions (§4), the figures (§5).
- Its report in `seed_output.py`, its plain words in `seed_words.py`, registered in `seed.py`.
- `app/seed/ecom/v1.json`, **not** `app/seed/v1/`: migration `a398d591de7b` inserts a version for
  every file in `app/seed/v1/` and needs its category to exist already, which would break a fresh
  database.
- A migration after `7a2d4c9b1e30` that inserts the `ecom` category and its version 1.
- Tests: the setup checks clean; the seed file matches the code; a golden test on the sample files.

### 7.1 Several statement files — **OPEN**

A run takes **one file per upload**. If the bank sends one statement file per terminal, either the
client combines them into one workbook (one sheet each: every matching sheet is read), or the run
takes several statement uploads. Decide once the client's full set of files is seen.

---

## 8. Validation targets

The sample files cover different transactions (4 of about 100 card RRNs in common), so they test
the matching and the rates but not a full reconciliation. On them:

- statement: 126 rows (105 purchases, 21 refunds); gateway: 119 rows (22 Tamara);
- matched: 4, every one with equal amount and equal commission excluding VAT;
- all 105 statement purchases on contract (R1), all VAT at 15% (R2);
- 14 card-verification pairs, 21.28 SAR.

The figures for the golden test are set once the client sends matching files.
