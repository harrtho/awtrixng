"""Tests for the exception of a rejected backup."""

import copy
import pickle

import pytest

import awtrixng
from awtrixng import ApiError, BadRequestError, RestoreRejectedError
from awtrixng.models.restore import RestoreResult

# A text that is no real entry name, and that no other value of a test holds.
_MARK = "REJECTMARK-9081-wd"


def _result(error: str | None = "truncated archive") -> RestoreResult:
    return RestoreResult.model_validate(
        {
            "ok": False,
            "error": error,
            "applied": {"settings": 1, "icons": 2},
            "warnings": [f"skipped unknown entry '{_MARK}.bin'"],
        }
    )


def test_is_a_bad_request() -> None:
    assert RestoreRejectedError.__bases__ == (BadRequestError,)
    assert issubclass(RestoreRejectedError, ApiError)


def test_is_exported() -> None:
    assert "RestoreRejectedError" in awtrixng.__all__
    assert awtrixng.RestoreRejectedError is RestoreRejectedError


def test_keeps_the_result_and_the_details_of_a_400() -> None:
    result = _result()
    error = RestoreRejectedError(result)

    assert error.result is result
    assert error.status == 400
    assert error.code is None
    assert error.message == "truncated archive"
    assert error.field is None


def test_the_text_is_the_status_and_the_reason() -> None:
    assert str(RestoreRejectedError(_result())) == "HTTP 400: truncated archive"


def test_a_result_without_a_reason_has_no_message() -> None:
    error = RestoreRejectedError(_result(None))

    assert error.message is None
    assert str(error) == "HTTP 400"


def test_the_text_and_the_repr_show_no_warning() -> None:
    error = RestoreRejectedError(_result())

    for shown in (str(error), repr(error), repr([error]), str(error.args)):
        assert _MARK not in shown


def test_survives_pickling_and_copying() -> None:
    error = RestoreRejectedError(_result())

    for same in (pickle.loads(pickle.dumps(error)), copy.copy(error)):
        assert type(same) is RestoreRejectedError
        assert vars(same) == vars(error)
        assert str(same) == str(error)
        assert same.result == error.result


def test_is_caught_as_a_bad_request() -> None:
    with pytest.raises(BadRequestError) as caught:
        raise RestoreRejectedError(_result())

    assert isinstance(caught.value, RestoreRejectedError)
