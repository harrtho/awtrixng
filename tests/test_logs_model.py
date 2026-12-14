"""Tests for the model of a page of the log."""

import json
import logging
from typing import Any

import pytest
from pydantic import ValidationError

from awtrixng import ResponseModel
from awtrixng.models.logs import LogPage
from tests.unknown_fields import unknown_fields

# A text that is no real log line, and that no other value of a test holds.
_MARK = "LOGMARK-7731-qp"


def _page(**changes: Any) -> dict[str, Any]:
    return {"next": 3, "lines": [f"12:00:01 {_MARK} a", "12:00:02 b", "12:00:03 c"]} | (
        changes
    )


def test_reads_the_number_and_the_lines() -> None:
    page = LogPage.model_validate(_page())

    assert page.next == 3
    assert page.lines == [f"12:00:01 {_MARK} a", "12:00:02 b", "12:00:03 c"]


def test_is_a_response_model() -> None:
    assert issubclass(LogPage, ResponseModel)


def test_reads_json() -> None:
    page = LogPage.model_validate_json(json.dumps(_page()))

    assert page.next == 3
    assert len(page.lines) == 3


def test_the_number_of_the_first_line() -> None:
    assert LogPage.model_validate(_page()).first == 1
    assert LogPage.model_validate(_page(next=100)).first == 98


def test_an_empty_page_has_no_first_line() -> None:
    assert LogPage.model_validate({"next": 7, "lines": []}).first is None


def test_an_empty_log_is_valid() -> None:
    page = LogPage.model_validate({"next": 0, "lines": []})

    assert (page.next, page.lines, page.first) == (0, [], None)


def test_the_largest_number_is_valid() -> None:
    page = LogPage.model_validate({"next": 2**32 - 1, "lines": ["a"]})

    assert page.first == 2**32 - 1


@pytest.mark.parametrize("next_", [-1, 2**32, 2**64])
def test_a_number_out_of_range_is_an_error(next_: int) -> None:
    with pytest.raises(ValidationError):
        LogPage.model_validate({"next": next_, "lines": []})


@pytest.mark.parametrize("missing", ["next", "lines"])
def test_a_missing_field_is_an_error(missing: str) -> None:
    data = _page()
    del data[missing]

    with pytest.raises(ValidationError):
        LogPage.model_validate(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"next": "3"},
        {"next": 3.0},
        {"next": True},
        {"next": None},
        {"lines": None},
        {"lines": "abc"},
        {"lines": [1, 2, 3]},
        {"lines": ["a", None, "c"]},
        {"lines": [["a"], "b", "c"]},
        {"lines": {"a": 1}},
    ],
)
def test_a_wrong_type_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        LogPage.model_validate(_page(**changes))


def test_more_lines_than_the_number_is_an_error() -> None:
    with pytest.raises(ValidationError):
        LogPage.model_validate({"next": 2, "lines": ["a", "b", "c"]})


def test_lines_without_a_number_are_an_error() -> None:
    with pytest.raises(ValidationError):
        LogPage.model_validate({"next": 0, "lines": ["a"]})


def test_as_many_lines_as_the_number_is_valid() -> None:
    assert LogPage.model_validate({"next": 3, "lines": ["a", "b", "c"]}).first == 1


def test_strict_types_hold_when_reading_json() -> None:
    with pytest.raises(ValidationError):
        LogPage.model_validate_json(json.dumps(_page(next="3")))


def test_empty_and_repeated_lines_are_kept() -> None:
    page = LogPage.model_validate({"next": 4, "lines": ["", "same", "same", ""]})

    assert page.lines == ["", "same", "same", ""]


def test_unknown_fields_are_kept() -> None:
    page = LogPage.model_validate(_page(level="info"))

    assert page.model_extra == {"level": "info"}
    assert unknown_fields(page) == ["level"]


def test_known_fields_are_not_unknown() -> None:
    assert unknown_fields(LogPage.model_validate(_page())) == []


def test_repr_and_str_show_no_line() -> None:
    page = LogPage.model_validate(_page())

    for shown in (repr(page), str(page), repr([page]), str([page])):
        assert _MARK not in shown
        assert "next=3" in shown
        assert "line_count=3" in shown


def test_unknown_keys_are_kept_but_not_in_repr_or_str() -> None:
    page = LogPage.model_validate(_page(extra=f"{_MARK}-extra", other=6))

    assert page.model_extra == {"extra": f"{_MARK}-extra", "other": 6}
    for shown in (repr(page), str(page)):
        assert _MARK not in shown
        assert "extra" not in shown
        assert "other" not in shown
    assert page.model_dump()["extra"] == f"{_MARK}-extra"


def test_the_lines_are_in_dumps_and_in_equality() -> None:
    page = LogPage.model_validate(_page())

    assert page.model_dump()["lines"][0].endswith(f"{_MARK} a")
    assert page == LogPage.model_validate(_page())
    assert page != LogPage.model_validate(_page(lines=["x", "y", "z"]))


@pytest.mark.parametrize(
    "changes",
    [
        {"next": f"{_MARK}"},
        {"lines": [f"{_MARK}", 5]},
        {"lines": f"{_MARK}"},
        {"next": 1, "lines": [_MARK, _MARK]},
    ],
)
def test_errors_show_no_value(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as caught:
        LogPage.model_validate(_page(**changes))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value.errors(include_input=False))
    assert _MARK not in caught.value.json(include_input=False)


def test_validation_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        LogPage.model_validate(_page())

    assert _MARK not in caplog.text
