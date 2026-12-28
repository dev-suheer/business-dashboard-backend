"""The setup written out for an AI (Copy for AI on the Configuration screen).

None of these needs a database: the text is made from a setup alone, and the
endpoint is given a session that holds one category.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.config_model.check import formulas
from app.config_model.models import CategoryConfig
from app.config_model.seed import CATEGORIES, load_seed
from app.core.config import settings
from app.db.models import Category, CategoryVersion
from app.db.session import get_session
from app.expr.help import FUNCTIONS
from app.main import app
from app.models import UserPublic
from app.services.configs import blank
from app.services.summary import summary

SAVED = datetime(2026, 12, 10, tzinfo=UTC)
JSON_PART = "## The complete setup, as JSON"


def _text(config: CategoryConfig) -> str:
    return summary(
        name="Some category",
        description="",
        version=3,
        saved_at=SAVED,
        note="Raised the\n\n## tolerance",
        config=config,
    )


@pytest.mark.parametrize("key", CATEGORIES)
def test_the_json_is_the_whole_setup(key: str) -> None:
    config = load_seed(key)
    body = _text(config).split("```json\n")[1].split("\n```")[0]
    assert CategoryConfig.model_validate(json.loads(body)) == config


@pytest.mark.parametrize("key", CATEGORIES)
def test_the_readable_part_has_every_rule_rate_and_name(key: str) -> None:
    config = load_seed(key)
    readable = _text(config).split(JSON_PART)[0]
    assert config.model is not None
    missing = [
        (path, formula)
        for path, formula in formulas(config)
        if path.startswith("model.") and formula not in readable
    ]
    assert missing == []
    for upload in config.inputs:
        for sheet in upload.sheets:
            for column in sheet.columns:
                assert f"`{column.field}`" in readable
    for rate in config.parameters:
        assert f"`param.{rate.key}` = {rate.value}" in readable
    for exception in config.exceptions:
        assert f"`{exception.code}` ({exception.severity})" in readable
    for tab in config.output.tabs:
        for output in [*tab.columns, *tab.lookup_columns]:
            assert f"`{output.key}`" in readable
        for block in tab.blocks:
            for value in block.values:
                assert f"`{value.metric}`" in readable


def test_every_function_a_formula_can_call_is_listed() -> None:
    text = _text(load_seed("food"))
    assert [call for call, _ in FUNCTIONS.values() if call not in text] == []


def test_a_note_stays_on_its_line() -> None:
    assert "Raised the ## tolerance" in _text(load_seed("food"))


def test_a_category_with_no_rules_yet_says_so() -> None:
    assert "has no rules yet" in _text(blank("ecom"))


# --- the endpoint ------------------------------------------------------------------


class _OneCategory:
    """A session that finds one category, or none."""

    def __init__(self, found: Category | None) -> None:
        self.found = found

    def scalar(self, _statement: Any) -> Category | None:
        return self.found


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(get_current_user, None)


def _give(found: Category | None) -> None:
    app.dependency_overrides[get_session] = lambda: _OneCategory(found)


URL = f"{settings.API_V1_STR}/categories/travel/summary"


def test_the_endpoint_gives_the_version_in_use(client: TestClient) -> None:
    config = load_seed("travel")
    version = CategoryVersion(
        number=4, config=config.model_dump(mode="json"), note="", created_at=SAVED
    )
    _give(
        Category(key="travel", name="Travel", description="", current_version=version)
    )
    app.dependency_overrides[get_current_user] = lambda: UserPublic(username="tester")
    response = client.get(URL)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["name"], body["version"]) == ("Travel", 4)
    assert "Version in use: 4, saved 2026-12-10" in body["text"]


def test_an_unknown_category_is_not_found(client: TestClient) -> None:
    _give(None)
    app.dependency_overrides[get_current_user] = lambda: UserPublic(username="tester")
    assert client.get(URL).status_code == 404


def test_the_endpoint_needs_a_login(client: TestClient) -> None:
    _give(None)
    assert client.get(URL).status_code == 401
