"""Tests for the exception hierarchy."""

import pickle

import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    AwtrixError,
    BackupError,
    BackupFormatError,
    BackupRestoreError,
    BadRequestError,
    ConfirmationRequiredError,
    ConflictError,
    ConnectionFailed,
    DeviceBusyError,
    DiscoveryError,
    FirmwareUpdateError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
    RestoreRejectedError,
    ScriptError,
    UnavailableError,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
    exceptions,
)

_BASES: dict[type[Exception], type[Exception]] = {
    AwtrixError: Exception,
    ConnectionFailed: AwtrixError,
    RequestTimeout: AwtrixError,
    InvalidResponseError: AwtrixError,
    ConfirmationRequiredError: AwtrixError,
    WebUiRoutesDisabledError: AwtrixError,
    UnsupportedFeatureError: AwtrixError,
    ScriptError: AwtrixError,
    DiscoveryError: AwtrixError,
    FirmwareUpdateError: AwtrixError,
    BackupError: AwtrixError,
    BackupFormatError: BackupError,
    BackupRestoreError: AwtrixError,
    ApiError: AwtrixError,
    BadRequestError: ApiError,
    RestoreRejectedError: BadRequestError,
    AuthenticationError: ApiError,
    ForbiddenError: ApiError,
    NotFoundError: ApiError,
    ConflictError: ApiError,
    PayloadTooLargeError: ApiError,
    InvalidValueError: ApiError,
    InsufficientStorageError: ApiError,
    NotPersistedError: InsufficientStorageError,
    UnavailableError: ApiError,
    DeviceBusyError: UnavailableError,
}


@pytest.mark.parametrize(("exception", "base"), _BASES.items())
def test_exception_has_its_base(
    exception: type[Exception], base: type[Exception]
) -> None:
    assert exception.__bases__ == (base,)


def test_all_exceptions_are_in_the_hierarchy_table() -> None:
    defined = {
        value
        for value in vars(exceptions).values()
        if isinstance(value, type) and issubclass(value, Exception)
    }

    assert defined == set(_BASES)


@pytest.mark.parametrize("exception", _BASES)
def test_exception_is_exported(exception: type[Exception]) -> None:
    assert exception.__name__ in awtrixng.__all__
    assert getattr(awtrixng, exception.__name__) is exception


def test_unsupported_feature_is_not_an_api_error() -> None:
    assert not issubclass(UnsupportedFeatureError, ApiError)


def test_api_error_keeps_the_error_details() -> None:
    error = InvalidValueError(422, "validationFailed", "out of range", "brightness")

    assert error.status == 422
    assert error.code == "validationFailed"
    assert error.message == "out of range"
    assert error.field == "brightness"


def test_api_error_details_are_optional() -> None:
    error = ApiError(500)

    assert (error.code, error.message, error.field) == (None, None, None)


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (
            ApiError(422, "validationFailed", "out of range", "brightness"),
            "HTTP 422 validationFailed: out of range (field: brightness)",
        ),
        (
            ApiError(404, "notFound", "app not found"),
            "HTTP 404 notFound: app not found",
        ),
        (ApiError(500, "internalError"), "HTTP 500 internalError"),
        (ApiError(413, message="body too large"), "HTTP 413: body too large"),
        (ApiError(502), "HTTP 502"),
        (
            UnsupportedFeatureError("radio stations", "esp32"),
            "radio stations is not supported on platform esp32",
        ),
        (ScriptError("syntax error"), "syntax error"),
        (ScriptError("syntax error", line=3), "syntax error (line 3)"),
        (ScriptError("nil value", hook="draw"), "nil value (hook draw)"),
        (ScriptError("nil value", 7, "draw"), "nil value (line 7, hook draw)"),
    ],
)
def test_error_text_is_readable(error: AwtrixError, text: str) -> None:
    assert str(error) == text


def test_unsupported_feature_keeps_its_details() -> None:
    error = UnsupportedFeatureError("radio stations", "esp32")

    assert error.feature == "radio stations"
    assert error.platform == "esp32"


def test_script_error_keeps_its_details() -> None:
    error = ScriptError("nil value", 7, "draw")

    assert (error.message, error.line, error.hook) == ("nil value", 7, "draw")


@pytest.mark.parametrize(
    "error",
    [
        NotPersistedError(507, "insufficientStorage", "applied, not saved yet"),
        UnsupportedFeatureError("radio stations", "esp32"),
        ScriptError("nil value", 7, "draw"),
    ],
)
def test_error_survives_pickling(error: AwtrixError) -> None:
    copy = pickle.loads(pickle.dumps(error))

    assert type(copy) is type(error)
    assert vars(copy) == vars(error)
    assert str(copy) == str(error)
