"""Tests for durations in requests."""

from datetime import timedelta
from typing import Annotated, Literal

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import DurationValue, RequestModel
from awtrixng.models.base import _NULLABLE, _wire_dump


class _Request(RequestModel):
    duration_ms: DurationValue | None = None
    hold_ms: Annotated[DurationValue | None, _NULLABLE] = None
    step_list: list[DurationValue] | None = None


def test_duration_value_is_exported() -> None:
    assert "DurationValue" in awtrixng.__all__


@pytest.mark.parametrize(
    ("value", "milliseconds"),
    [
        (0, 0),
        (1500, 1500),
        (-1, -1),
        (10**12, 10**12),
        (timedelta(), 0),
        (timedelta(milliseconds=1), 1),
        (timedelta(seconds=1.5), 1500),
        (timedelta(microseconds=2000), 2),
        (timedelta(minutes=2), 120_000),
        (timedelta(days=1), 86_400_000),
        (timedelta(milliseconds=-1), -1),
        # Too long to be exact as a number of seconds in a float.
        (timedelta(days=999_999, milliseconds=1), 86_399_913_600_001),
    ],
)
def test_duration_is_sent_as_milliseconds(
    value: int | timedelta, milliseconds: int
) -> None:
    request = _Request(duration_ms=value)

    assert request.duration_ms == milliseconds
    assert _wire_dump(request) == {"durationMs": milliseconds}


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        1.0,
        1.5,
        "1000",
        b"1000",
        [1000],
        timedelta(microseconds=1),
        timedelta(milliseconds=1, microseconds=1),
        timedelta(microseconds=-1),
        timedelta(microseconds=1500),
    ],
)
def test_invalid_duration_is_rejected(value: object) -> None:
    with pytest.raises(ValidationError):
        _Request.model_validate({"duration_ms": value})


def test_float_is_rejected_by_the_type_checker_too() -> None:
    with pytest.raises(ValidationError):
        _Request(duration_ms=1.5)  # type: ignore[arg-type]


def test_duration_is_converted_on_assignment() -> None:
    request = _Request()

    request.duration_ms = timedelta(seconds=2)

    assert request == _Request(duration_ms=2000)


def test_failed_assignment_keeps_the_duration() -> None:
    request = _Request(duration_ms=1)

    with pytest.raises(ValidationError, match="whole milliseconds"):
        request.duration_ms = timedelta(microseconds=1)

    assert request.duration_ms == 1


def test_durations_in_a_list_are_converted() -> None:
    request = _Request(step_list=[1, timedelta(seconds=1)])

    assert _wire_dump(request) == {"stepList": [1, 1000]}


def test_duration_cannot_be_none_unless_nullable() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _Request(duration_ms=None)


def test_nullable_duration_is_sent_as_null() -> None:
    assert _wire_dump(_Request(hold_ms=None)) == {"holdMs": None}


def test_duration_set_by_a_copy_is_converted() -> None:
    request = _Request().model_copy(update={"duration_ms": timedelta(seconds=1)})

    assert request == _Request(duration_ms=1000)
    assert _wire_dump(request) == {"durationMs": 1000}


def test_invalid_duration_set_by_a_copy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _Request().model_copy(update={"duration_ms": 1.5})


def test_duration_added_in_place_is_sent_as_milliseconds() -> None:
    request = _Request(step_list=[])
    assert request.step_list is not None

    request.step_list.append(timedelta(seconds=1))

    assert _wire_dump(request) == {"stepList": [1000]}
    assert request.model_dump(exclude_unset=True) == {"step_list": [1000]}


@pytest.mark.parametrize("value", [timedelta(microseconds=1), 1.5, True, "1000", None])
def test_invalid_duration_added_in_place_is_not_sent(value: object) -> None:
    request = _Request(step_list=[])
    assert request.step_list is not None
    request.step_list.append(value)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="_Request holds an invalid value"):
        _wire_dump(request)


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_duration_has_a_json_schema(
    mode: Literal["validation", "serialization"],
) -> None:
    schema = _Request.model_json_schema(mode=mode)

    assert len(schema["properties"]) == len(_Request.model_fields)
