"""Tests for the model of the link of an icon to its hub."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import IconOrigin
from tests.unknown_fields import unknown_fields

_ANSWER: dict[str, Any] = {
    "name": "mail.gif",
    "hub": "https://icons.example.org/icons/",
    "slug": "mail",
    "sha256": "0123456789abcdef" * 4,
}


def _parse(answer: object) -> IconOrigin:
    return IconOrigin.model_validate_json(json.dumps(answer))


def test_wire_names() -> None:
    names = {name: field.alias for name, field in IconOrigin.model_fields.items()}

    assert names == {
        "name": "name",
        "hub": "hub",
        "slug": "slug",
        "sha256": "sha256",
    }


def test_model_is_exported() -> None:
    assert "IconOrigin" in awtrixng.__all__


def test_a_link_is_read() -> None:
    result = _parse(_ANSWER)

    assert result.name == "mail.gif"
    assert result.hub == "https://icons.example.org/icons/"
    assert result.slug == "mail"
    assert result.sha256 == "0123456789abcdef" * 4
    assert unknown_fields(result) == []


def test_the_answer_is_read_completely() -> None:
    dumped = _parse(_ANSWER).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == _ANSWER


def test_missing_keys_and_nulls_give_none() -> None:
    missing = _parse({})
    nulled = _parse({"name": None, "hub": None, "slug": None, "sha256": None})

    assert [missing.name, missing.hub, missing.slug, missing.sha256] == [None] * 4
    assert missing.model_fields_set == set()
    assert [nulled.name, nulled.hub, nulled.slug, nulled.sha256] == [None] * 4
    assert nulled.model_fields_set == {"name", "hub", "slug", "sha256"}


def test_unknown_keys_are_kept() -> None:
    result = _parse({**_ANSWER, "added": 5})

    assert result.model_extra == {"added": 5}
    assert unknown_fields(result) == ["added"]


def test_the_value_is_kept_as_the_clock_wrote_it() -> None:
    result = _parse({"name": "A.GIF", "hub": "", "slug": "X", "sha256": "ABC"})

    assert (result.name, result.hub, result.slug, result.sha256) == (
        "A.GIF",
        "",
        "X",
        "ABC",
    )


@pytest.mark.parametrize("key", ["name", "hub", "slug", "sha256"])
def test_a_value_that_is_no_text_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match=key):
        _parse({**_ANSWER, key: 1})
