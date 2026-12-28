"""A category's setup written out for an AI: everything it needs to suggest a
change, in one text a user copies from the Configuration screen.

It is made from the saved setup alone, so it holds the rules and the rates but
nothing of any run: no upload, no order, no customer, no login. The readable
part follows a run from the uploads to the report; the whole setup follows as
JSON, so nothing the readable part shortens is lost.
"""

import json
from collections.abc import Iterable
from datetime import datetime

from app.config_model.models import (
    Breakdown,
    CategoryConfig,
    InputFile,
    InputSheet,
    Model,
    Named,
    OutputColumn,
    OutputTab,
    Raise,
    Section,
)
from app.expr.help import FUNCTIONS

INTRODUCTION = """\
This describes one category of a reconciliation system, exactly as it is set up now. \
The system compares our own sales export (the portal) with the files of a vendor or a \
bank, flags what disagrees, works out what is owed, and writes an Excel report. A \
category is a setup, not code: its uploads, rates, rules, figures and report are all \
data, edited on the Configuration screen. Each save is a new version, which the next \
run uses.

A run goes through these steps, in this order:

1. Read each upload: find its sheets by their header texts, read the columns, work out \
the sheet's own fields, and drop the rows its filter leaves out.
2. Work out the fields that look into other uploads.
3. Make the orders from the rows, by pairing or by gathering.
4. Raise the exceptions of the upload rows.
5. Work out each order's fields, top to bottom, then the run values. Stop the run if a \
stop holds.
6. Give each order a status: the first status rule that holds decides it. Then raise \
the order exceptions.
7. Check the wallet history, when the setup has that check and the file is uploaded.
8. Raise the once-per-run exceptions, work out the figures, top to bottom, and write \
the report."""

INSTRUCTIONS = """\
The user will ask you to explain or change this category. When you suggest a change:

- Use only the names, lists and functions in this document. Never invent one. If \
something is missing or unclear, ask.
- The editor cannot import a setup: the user makes each change by hand. Give the \
changes as numbered steps, each with where it is, the current value and the complete \
new value, ready to paste.
- Say where each change is made. Everything is on the category's Edit screen:
  - an upload's columns, an order's fields, the figures and the report's columns: \
click it on the canvas, then edit its formula in the bar at the top
  - how an upload is recognised and which of its rows are read: **Settings** on the \
upload's card
  - pairing, gathering, groups, lookup tables: **How orders are made**
  - status rules, checks, exceptions, run values, stops, lists: **Rules and exceptions**
  - rates, tolerances, dates: **Rates and tolerances**
  - the History line, the file name, texts and labels: **Workbook settings**
  - a table's parts, totals and fixed rows: **Sheet layout**
- Order matters: a field or a figure can read only the ones above it, and only the \
first status rule that holds is used.
- An exception a rule raises must also be in the exception list, with a severity.
- Say plainly whether a change moves the amount payable, and what else uses the part \
you change.
- Suggest trying it on files whose result is known, after saving. Earlier versions are \
kept and can be opened and saved again."""

LANGUAGE = """\
Formulas are like Excel's, but read names instead of cells:

- A name is a field, a figure or a run value: `due`. A dot goes into something: \
`portal.order_total` is the portal row's order_total, `param.tolerance` a rate or \
tolerance from the list above.
- Operators: `+ - * /`, `&` joins text, and `= <> < <= > >=` compare. `=` ignores \
upper and lower case. Text goes in double quotes.
- There is no `AND` or `OR` between conditions: write `AND(a, b)`, `OR(a, b)`.
- Arithmetic with a blank gives a blank; `N(x)` turns a blank into 0. Dividing by zero \
fails the run, so guard it with `IF`.
- A function that takes `"set"` works its formula out on each member of that list: \
`SUMX("settled", N(due))`. The lists are each upload's rows, the lists defined above, \
an order's own rows and groups, and the ones every run has: `entities` (every order) \
and `exceptions`; with pairing, also `inactive` and `duplicates`.
- Money is exact decimal. `MONEY(x)` rounds half up to cents; round a total once, at \
the end.

Only these functions exist:"""


def summary(
    *,
    name: str,
    description: str,
    version: int,
    saved_at: datetime,
    note: str,
    config: CategoryConfig,
) -> str:
    """The setup as Markdown, for an AI to read."""
    out = [f"# {name}: reconciliation category, complete setup", ""]
    out += [
        f"- Called in the system: {_code(config.category)}",
        f"- Version in use: {version}, saved {saved_at:%Y-%m-%d}",
    ]
    if note:
        out.append(f"- Note on this version: {_line(note)}")
    if description:
        out.append(f"- Description: {_line(description)}")
    out += _part("How the system works", [INTRODUCTION])
    out += _part("What you are asked to do", [INSTRUCTIONS])
    out += _part("Uploads", _uploads(config))
    out += _part("Rates and tolerances", _parameters(config))
    if config.model is None:
        out += _part(
            "Rules",
            ["This category has no rules yet, so no run can be started on it."],
        )
    else:
        out += _part("How orders are made", _orders(config.model))
        out += _part("Each order's fields", _named(config.model.fields))
        out += _part("Rules and exceptions", _rules(config, config.model))
        out += _part("Figures", _named(config.model.metrics))
        out += _part("The History line", _history(config.model))
    out += _part("Exception list", _exceptions(config))
    out += _part("Report workbook", _report(config))
    out += _part("Writing formulas", [LANGUAGE, "", *_functions()])
    out += _part("The complete setup, as JSON", _json(config))
    return "\n".join(out) + "\n"


# --- Writing it ---------------------------------------------------------------


def _part(title: str, lines: list[str]) -> list[str]:
    return ["", f"## {title}", "", *(lines or ["None."])]


def _sub(title: str, lines: list[str]) -> list[str]:
    """A titled group of lines, left out when there is nothing in it."""
    return [f"### {title}", "", *lines, ""] if lines else []


def _line(value: str) -> str:
    """Text on one line, so it cannot break out of its place in a list."""
    return " ".join(value.split())


def _code(value: str) -> str:
    """A name or a formula, as it is written in the setup."""
    fence = "``" if "`" in value else "`"
    pad = " " if fence == "``" or not value else ""
    return f"{fence}{pad}{value}{pad}{fence}"


def _codes(values: Iterable[str]) -> str:
    return ", ".join(_code(v) for v in values)


def _named(items: Iterable[Named]) -> list[str]:
    return [f"- {_code(n.key)} = {_code(n.formula)}" for n in items]


def _about(text: str | None) -> str:
    return f" {_line(text)}" if text else ""


# --- The uploads ----------------------------------------------------------------

_KINDS = {
    "rows": "rows to reconcile",
    "wallet": "the wallet history, read by the wallet check",
    "reference": "a file to look things up in, no part of the reconciliation",
}


def _uploads(config: CategoryConfig) -> list[str]:
    out: list[str] = []
    for file in config.inputs:
        out += _upload(file)
    return out


def _upload(file: InputFile) -> list[str]:
    facts = ["required" if file.required else "optional", _KINDS[file.kind]]
    if not file.shown:
        facts.append("accepted, but not offered on the upload screen")
    out = [f"### {_line(file.title)} ({_code(file.role)})", ""]
    out += [f"{_line(file.caption)}. {'; '.join(facts).capitalize()}.", ""]
    for sheet in file.sheets:
        out += _sheet(file, sheet)
    return out


def _sheet(file: InputFile, sheet: InputSheet) -> list[str]:
    out = [
        f"**Sheet {_code(sheet.key)}** ({_line(sheet.name)}), "
        f"its rows are the list {_code(sheet.set or file.role)}:",
        "",
    ]
    if sheet.fingerprint:
        out.append(f"- Recognised by all of these headers: {_codes(sheet.fingerprint)}")
    if sheet.exclude:
        out.append(f"- Not this sheet if it has any of: {_codes(sheet.exclude)}")
    if sheet.optional:
        out.append("- The sheet may be missing from the file")
    if sheet.first_only:
        out.append("- Only the first matching sheet is read")
    if sheet.filter is not None:
        out.append(f"- Only rows where {_code(sheet.filter)}")
    if sheet.unique is not None:
        out.append(
            f"- Repeated rows are dropped: same {_codes(sheet.unique.keys)}, "
            f"compared where {_code(sheet.unique.when)}"
        )
        if sheet.unique.exception is not None:
            out.append(f"  - each raises {_raise(sheet.unique.exception)}")
    out += [
        f"- The file is refused if a row has {_code(r.when)}, "
        f"with the message {_code(r.message)}"
        for r in sheet.rejects
    ]
    out += ["", "Columns:", ""]
    for column in sheet.columns:
        facts: list[str] = [column.type]
        if column.required:
            facts.append("must be in the file")
        if column.skip_if_blank:
            facts.append("a row without it is skipped")
        out.append(
            f"- {_code(column.field)}: header {_codes(column.headers)} "
            f"({', '.join(facts)})"
        )
    if sheet.fields:
        out += ["", "Worked out on each row:", "", *_named(sheet.fields)]
    return [*out, ""]


def _parameters(config: CategoryConfig) -> list[str]:
    return [
        f"- {_code(f'param.{p.key}')} = {p.value} ({_line(p.label)}; {p.kind}"
        f"{'; one run may override it through the API' if p.overridable else ''})"
        for p in config.parameters
    ]


# --- The orders and the rules -----------------------------------------------------


def _orders(model: Model) -> list[str]:
    out: list[str] = []
    if model.builder == "pair":
        out += ["Two uploads' rows are paired, one to one, by a key:", ""]
        out += [
            f"- {_code(s.role)} by {_code(s.key)}, only rows where {_code(s.active)}"
            for s in model.sides
        ]
        names = [s.role for s in model.sides]
        out += [
            "",
            "Each order has "
            + _codes([*names, *(f"{n}_active" for n in names)])
            + ", "
            + _codes(f"{n}_copies" for n in names)
            + " and `key`. Rows left out are the list `inactive`; keys found more "
            "than once on one side are the list `duplicates`.",
            "",
        ]
    else:
        out += ["Rows with the same key are gathered into one order:", ""]
        for m in model.members:
            line = f"- rows of {_code(m.set)} by {_code(m.key)}, as {_code(m.name)}"
            if m.primary:
                line += f": one row, the earliest by {_codes(m.primary)}"
                if m.repeats is not None:
                    line += f"; the others are the order's list {_code(m.repeats)}"
            else:
                line += ": a list of the order's own"
            out.append(line)
        out.append("")
    for group in model.groups:
        out += _sub(
            f"Group {_code(group.name)}: each order's {_code(group.of)} "
            f"by {_code(group.key)}",
            _named(group.fields) or ["No fields of its own."],
        )
    out += _sub(
        "Lookup tables",
        [
            f"- {_code(t.key)}: from {_code(t.by)} to {_code(t.value)} over "
            f"{_code(t.set)}; a repeated key keeps the {t.combine}"
            + (f", then {_code(t.then)}" if t.then is not None else "")
            for t in model.lookups
        ],
    )
    for spec in model.row_fields:
        out += _sub(
            f"Fields of {_code(spec.set)} rows, once every upload is read",
            _named(spec.fields),
        )
    return [*out, f"Orders are listed by {_codes(model.sort)}, blank first."]


def _raise(spec: Raise) -> str:
    line = f"{_code(spec.code)}, saying {_code(spec.detail)}"
    if spec.amount is not None:
        line += f", amount {_code(spec.amount)}"
    if spec.order_no is not None:
        line += f", order {_code(spec.order_no)}"
    return line


def _rules(config: CategoryConfig, model: Model) -> list[str]:
    out = _sub(
        "Upload rows",
        [
            f"- For each of {_code(r.over)} where {_code(r.when)}: raise {_raise(r)}."
            f"{_about(r.about)}"
            for r in model.row_rules
        ],
    )
    out += _sub("Run values", _named(model.context))
    out += _sub(
        "Stop the run",
        [
            f"- When {_code(s.when)}, with the message {_code(s.message)}."
            f"{_about(s.about)}"
            for s in model.stops
        ],
    )
    status: list[str] = []
    for number, rule in enumerate(model.rules, start=1):
        if rule.checks:
            does = (
                f"run the checks; status {_code(rule.clean or '')} if none fails, "
                f"{_code(rule.broken or '')} if any does"
            )
        else:
            does = f"status {_code(rule.verdict or '')}"
        if rule.exception is not None:
            does += f"; raise {_raise(rule.exception)}"
        if rule.note is not None:
            does += f"; note {_code(rule.note)}"
        status.append(f"{number}. When {_code(rule.when)}: {does}.{_about(rule.about)}")
    out += _sub("Order status (`verdict`): the first that holds", status)
    out += _sub(
        "Checks, run by the status rules that say so",
        [
            f"- Fails when {_code(c.when)}: raise {_raise(c)}.{_about(c.about)}"
            for c in model.checks
        ],
    )
    out += _sub(
        "Order exceptions, whatever the status",
        [
            f"- When {_code(f.when)}"
            + (f", for each of the order's {_code(f.each)}" if f.each else "")
            + f": raise {_raise(f)}.{_about(f.about)}"
            for f in model.findings
        ],
    )
    out += _sub(
        "Once per run",
        [
            f"- When {_code(r.when)}: raise {_raise(r)}.{_about(r.about)}"
            for r in model.run_rules
        ],
    )
    out += _sub("Wallet check", _wallet(config, model))
    out += _sub(
        "Lists of orders and rows",
        [
            f"- {_code(s.key)}: {_code(s.over)} where {_code(s.where)}.{_about(s.about)}"
            for s in model.sets
        ],
    )
    return out


def _wallet(config: CategoryConfig, model: Model) -> list[str]:
    spec = model.wallet
    if spec is None:
        return []
    raised = [e.code for e in config.exceptions if e.code.startswith("WALLET_")]
    types = ", ".join(
        f"{_code(text)} is {_code(vertical)}"
        for text, vertical in spec.wallet_types.items()
    )
    out = [
        f"- Each row of {_code(spec.rows)} with a wallet amount is looked up in the "
        "wallet history, when that file is uploaded. It never moves the amount payable",
        f"- Amount {_code(spec.amount)}, tolerance {_code(spec.tolerance)}, date "
        f"{_code(spec.order_date)}, order id {_code(spec.sg_order_id)}, reference "
        f"{_code(spec.reference)}, vertical {_code(spec.vertical)}",
        f"- Wallet types in the history: {types or 'none'}",
    ]
    if spec.excluded is not None:
        out.append(f"- Not checked: rows of {_code(spec.excluded)}")
    if raised:
        out.append(f"- It can raise {_codes(raised)}")
    return out


def _history(model: Model) -> list[str]:
    return [
        f"- {_code(field)} = {_code(formula)}"
        for field, formula in model.history.model_dump().items()
    ]


def _exceptions(config: CategoryConfig) -> list[str]:
    return [
        f"- {_code(e.code)} ({e.severity}).{_about(e.about)}" for e in config.exceptions
    ]


# --- The report -------------------------------------------------------------------


def _report(config: CategoryConfig) -> list[str]:
    out: list[str] = []
    for number, tab in enumerate(config.output.tabs, start=1):
        out += _tab(number, tab)
    out += _sub("Texts the sheets can name", _named(config.output.texts))
    out += _sub(
        "Words for values",
        [
            f"- {_code(group)}: "
            + ", ".join(
                f"{_code(value)} is written {_code(words)}"
                for value, words in labels.items()
            )
            for group, labels in config.labels.items()
        ],
    )
    return out


def _tab(number: int, tab: OutputTab) -> list[str]:
    out = [f"### {number}. {_line(tab.title)} ({_code(tab.key)}, {tab.kind})", ""]
    if tab.requires is not None:
        out.append(f"- Written only when {_code(tab.requires)} is uploaded")
    if tab.source is not None:
        out.append(f"- A copy of the upload {_code(tab.source)}, as it arrived")
        if tab.hidden:
            out.append(f"- Leaves out the columns {_codes(tab.hidden)}")
    for number_, section in enumerate(tab.sections, start=1):
        out.append(f"- Part {number_}: {_section(section)}")
    out += [
        f"- Difference in {_code(key)} is shaded beyond {_code(formula)}"
        for key, formula in tab.tolerances.items()
    ]
    if tab.columns:
        out += ["", "Columns:", "", *(_column(c) for c in tab.columns)]
    if tab.lookup_columns:
        out += ["", "Look-up columns:", "", *(_column(c) for c in tab.lookup_columns)]
    for block in tab.blocks:
        # A block may have headers its figures do not reach; those hold no figure.
        cells = [
            f"{_line(header)}: {_code(value.metric)} ({value.kind})"
            for header, value in zip(block.headers, block.values, strict=False)
        ]
        out.append(f"- Block {_line(block.label or 'without a title')}: ")
        out += [f"  - {cell}" for cell in cells]
    if tab.breakdown is not None:
        out += _breakdown(tab.breakdown)
    return [*out, ""]


def _section(section: Section) -> str:
    when = f", only when {_code(section.when)} has rows" if section.when else ""
    if section.kind == "totals":
        return f"the totals row{when}"
    if section.kind == "block":
        return f"{len(section.rows)} fixed row(s){when}; see the JSON for their cells"
    if section.upload is not None:
        line = f"a row for each row of the upload {_code(section.upload)}"
    else:
        line = f"a row for each of {_code(section.set or '')}"
    if section.where != "TRUE":
        line += f" where {_code(section.where)}"
    if section.values:
        own = ", ".join(f"{_code(k)} = {_code(v)}" for k, v in section.values.items())
        line += f", with its own cells: {own}"
    return line + when


def _column(column: OutputColumn) -> str:
    if column.lookup is not None:
        found = column.lookup
        if found.key_column is not None:
            key = f"this row's {_code(found.key_column)}"
        else:
            key = _code(found.key_value or "")
        value = (
            f"finds {key} in {_code(found.match)} of the tab {_code(found.sheet)} "
            f"and shows {_code(found.value)}"
        )
    elif column.excel is not None:
        value = f"Excel formula {_code(column.excel)}"
    else:
        value = _code(column.value if column.value is not None else column.key)
    return f"- {_line(column.header)} ({_code(column.key)}, {column.kind}): {value}"


def _breakdown(spec: Breakdown) -> list[str]:
    split = f", split by its {_code(spec.parts)}" if spec.parts is not None else ""
    out = [
        f"- Breakdown {_line(spec.name_header)}: a row for each {_code(spec.name)} "
        f"over {_code(spec.set)}{split}; a member's share is by {_code(spec.basis)}"
    ]
    out += [f"  - total {_code(t.key)} = {_code(t.formula)}" for t in spec.totals]
    for column in spec.columns:
        adds = "counts members" if column.add == "count" else _code(column.value or "0")
        out.append(
            f"  - {_line(column.header)} ({column.kind}): {adds} "
            f"where {_code(column.when)}"
        )
    return out


# --- The formulas and the setup itself ----------------------------------------------


def _functions() -> list[str]:
    return [f"- {_code(call)}: {about}" for call, about in FUNCTIONS.values()]


def _json(config: CategoryConfig) -> list[str]:
    body = config.model_dump(mode="json", exclude_defaults=True)
    return [
        "The exact setup the sections above are written from. Settings left at their "
        "default are not listed.",
        "",
        "```json",
        json.dumps(body, ensure_ascii=False, separators=(",", ":")),
        "```",
    ]
