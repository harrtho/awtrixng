"""Tests for the models of the result of a restore."""

import json
import logging
from typing import Any

import pytest
from pydantic import ValidationError

from awtrixng import ResponseModel
from awtrixng.models.restore import RestoreApplied, RestoreResult
from tests.unknown_fields import unknown_fields

# A text that is no real warning, and that no other value of a test holds.
_MARK = "RESTOREMARK-4417-zq"

_COUNTS = {
    "wifi": 1,
    "system": 1,
    "settings": 1,
    "appLoop": 1,
    "radioStations": 2,
    "icons": 3,
    "iconOrigins": 1,
    "melodies": 4,
    "palettes": 5,
    "mp3": 6,
    "scripts": 7,
    "skipped": 8,
}


def _answer(**changes: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "applied": dict(_COUNTS),
        "warnings": [f"skipped unknown entry '{_MARK}.bin'", "skipped /ICONS/a.png"],
    } | changes


def test_reads_the_counts_by_their_names() -> None:
    result = RestoreResult.model_validate(_answer())

    assert result.ok is True
    assert result.error is None
    assert result.applied.wifi == 1
    assert result.applied.app_loop == 1
    assert result.applied.radio_stations == 2
    assert result.applied.icons == 3
    assert result.applied.icon_origins == 1
    assert result.applied.melodies == 4
    assert result.applied.palettes == 5
    assert result.applied.mp3 == 6
    assert result.applied.scripts == 7
    assert result.applied.skipped == 8
    assert result.warnings == [
        f"skipped unknown entry '{_MARK}.bin'",
        "skipped /ICONS/a.png",
    ]


def test_the_models_are_response_models() -> None:
    assert issubclass(RestoreResult, ResponseModel)
    assert issubclass(RestoreApplied, ResponseModel)


def test_reads_json() -> None:
    result = RestoreResult.model_validate_json(json.dumps(_answer()))

    assert result.applied.skipped == 8


def test_reads_a_rejection() -> None:
    result = RestoreResult.model_validate(
        _answer(ok=False, error="truncated archive", applied={"settings": 1})
    )

    assert result.ok is False
    assert result.error == "truncated archive"
    assert result.applied.settings == 1
    assert result.applied.icons is None


def test_a_missing_count_is_none() -> None:
    result = RestoreResult.model_validate({"ok": True, "applied": {}})

    assert result.applied == RestoreApplied()
    assert result.applied.wifi is None


def test_a_missing_applied_and_warnings_are_empty() -> None:
    result = RestoreResult.model_validate({"ok": True})

    assert result.applied == RestoreApplied()
    assert result.warnings == []


def test_the_ok_is_required() -> None:
    data = _answer()
    del data["ok"]

    with pytest.raises(ValidationError):
        RestoreResult.model_validate(data)


@pytest.mark.parametrize("ok", [1, 0, "true", "false", None, [True]])
def test_ok_must_be_a_bool(ok: object) -> None:
    with pytest.raises(ValidationError):
        RestoreResult.model_validate(_answer(ok=ok))


@pytest.mark.parametrize(
    "changes",
    [
        {"error": 5},
        {"error": ["a"]},
        {"warnings": None},
        {"warnings": "abc"},
        {"warnings": [1, 2]},
        {"warnings": ["a", None]},
        {"warnings": {"a": 1}},
        {"applied": None},
        {"applied": 3},
        {"applied": [1]},
    ],
)
def test_a_wrong_type_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RestoreResult.model_validate(_answer(**changes))


@pytest.mark.parametrize("name", list(_COUNTS))
@pytest.mark.parametrize("value", [-1, 1.5, 1.0, "1", True, [1]])
def test_a_count_must_be_a_whole_number_of_at_least_0(name: str, value: object) -> None:
    with pytest.raises(ValidationError):
        RestoreApplied.model_validate({name: value})


@pytest.mark.parametrize("name", list(_COUNTS))
def test_a_count_that_is_null_is_a_count_that_was_not_sent(name: str) -> None:
    applied = RestoreApplied.model_validate({name: None})

    assert applied == RestoreApplied()


def test_a_count_of_zero_is_valid() -> None:
    assert RestoreApplied.model_validate({"icons": 0}).icons == 0


def test_the_names_of_the_attributes_work_as_well() -> None:
    applied = RestoreApplied.model_validate({"app_loop": 2, "icon_origins": 3})

    assert (applied.app_loop, applied.icon_origins) == (2, 3)


def test_unknown_fields_are_kept() -> None:
    result = RestoreResult.model_validate(
        _answer(note="x", applied=_COUNTS | {"fonts": 2})
    )

    assert result.model_extra == {"note": "x"}
    assert result.applied.model_extra == {"fonts": 2}
    assert unknown_fields(result) == ["note", "fonts"]


def test_known_fields_are_not_unknown() -> None:
    assert unknown_fields(RestoreResult.model_validate(_answer())) == []


def test_repr_and_str_show_no_warning_error_or_unknown_key() -> None:
    result = RestoreResult.model_validate(
        _answer(ok=False, error=f"bad {_MARK}", extra=f"{_MARK}-extra", other=6)
    )

    for shown in (repr(result), str(result), repr([result]), str([result])):
        assert _MARK not in shown
        assert "extra" not in shown
        assert "other" not in shown
        assert "ok=False" in shown
        assert "warning_count=2" in shown
        assert "icons=3" in shown


def test_the_texts_are_in_dumps_and_in_equality() -> None:
    result = RestoreResult.model_validate(_answer(error=_MARK))

    assert result.model_dump()["error"] == _MARK
    assert _MARK in result.model_dump()["warnings"][0]
    assert result == RestoreResult.model_validate(_answer(error=_MARK))
    assert result != RestoreResult.model_validate(_answer(error="other"))


@pytest.mark.parametrize(
    "changes",
    [
        {"ok": _MARK},
        {"error": [_MARK]},
        {"warnings": [_MARK, 5]},
        {"warnings": _MARK},
        {"applied": {"icons": _MARK}},
        {"applied": _MARK},
    ],
)
def test_errors_show_no_value(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as caught:
        RestoreResult.model_validate(_answer(**changes))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value.errors(include_input=False))
    assert _MARK not in caught.value.json(include_input=False)


def test_validation_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        RestoreResult.model_validate(_answer())

    assert _MARK not in caplog.text
