"""Tests for the exception of a firmware update that was not confirmed."""

import copy
import pickle

import pytest

from awtrixng import AwtrixError, FirmwareUpdateError

# A text that is no real error of a clock, and that no other value of a test holds.
_MARK = "UPDATEMARK-7712-kc"


def test_is_an_awtrix_error() -> None:
    assert FirmwareUpdateError.__bases__ == (AwtrixError,)


def test_keeps_what_was_seen() -> None:
    error = FirmwareUpdateError("failed", "1.2.0", "1.2.0", _MARK)

    assert error.reason == "failed"
    assert error.previous_version == "1.2.0"
    assert error.version == "1.2.0"
    assert error.update_error == _MARK


def test_the_version_and_the_error_are_optional() -> None:
    error = FirmwareUpdateError("not_confirmed", "1.2.0")

    assert error.version is None
    assert error.update_error is None


@pytest.mark.parametrize(
    ("reason", "text"),
    [
        ("failed", "the clock reported that the firmware update failed"),
        ("not_confirmed", "the firmware update was not confirmed in time"),
    ],
)
def test_the_text_is_fixed_by_the_reason(reason: str, text: str) -> None:
    assert str(FirmwareUpdateError(reason, "1.2.0", None, _MARK)) == text


def test_the_text_and_the_repr_show_no_error_of_the_clock() -> None:
    error = FirmwareUpdateError("failed", "1.2.0", "1.3.0", _MARK)

    for shown in (str(error), repr(error), repr([error]), str(error.args)):
        assert _MARK not in shown


def test_the_cause_can_be_set() -> None:
    cause = TimeoutError()
    error = FirmwareUpdateError("not_confirmed", "1.2.0")
    error.__cause__ = cause

    with pytest.raises(FirmwareUpdateError) as caught:
        raise error

    assert caught.value.__cause__ is cause


def test_survives_pickling_and_copying() -> None:
    error = FirmwareUpdateError("failed", "1.2.0", "1.3.0", _MARK)

    for same in (pickle.loads(pickle.dumps(error)), copy.copy(error)):
        assert type(same) is FirmwareUpdateError
        assert vars(same) == vars(error)
        assert str(same) == str(error)
