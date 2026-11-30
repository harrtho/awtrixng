"""Tests for the exceptions of error answers."""

import json

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    UnavailableError,
)
from awtrixng._requests.errors import error_from_answer


def _body(**error: object) -> bytes:
    return json.dumps({"error": error}).encode()


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (400, "invalidPath", BadRequestError),
        (400, "invalidPinConfig", BadRequestError),
        (400, "badRequest", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (409, "nameTaken", ConflictError),
        (409, "scriptChanged", ConflictError),
        (409, "insufficientStorage", ConflictError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (413, "insufficientMemory", PayloadTooLargeError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (500, "storageError", ApiError),
        (501, "notSupported", ApiError),
        (503, "unavailable", UnavailableError),
        (503, "serviceBusy", DeviceBusyError),
        (503, "newCode", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
def test_error_answer_is_mapped(
    status: int, code: str, expected: type[ApiError]
) -> None:
    error = error_from_answer(
        status, _body(code=code, message="some reason", field="some.key")
    )

    assert type(error) is expected
    assert error.status == status
    assert error.code == code
    assert error.message == "some reason"
    assert error.field == "some.key"


@pytest.mark.parametrize("status", [201, 204, 301, 302, 304, 418, 502, 599])
def test_unknown_status_is_an_api_error(status: int) -> None:
    error = error_from_answer(status, b"")

    assert type(error) is ApiError
    assert error.status == status


@pytest.mark.parametrize("status", [400, 404, 409, 500])
def test_busy_code_needs_status_503(status: int) -> None:
    error = error_from_answer(status, _body(code="serviceBusy", message="busy"))

    assert not isinstance(error, DeviceBusyError)


@pytest.mark.parametrize(
    "message", ["applied, not saved yet", "restored, not saved yet"]
)
def test_change_that_is_not_saved_is_told_apart(message: str) -> None:
    error = error_from_answer(507, _body(code="insufficientStorage", message=message))

    assert type(error) is NotPersistedError


@pytest.mark.parametrize("message", ["storage full", "write failed", ""])
def test_full_store_is_no_unsaved_change(message: str) -> None:
    error = error_from_answer(507, _body(code="insufficientStorage", message=message))

    assert type(error) is InsufficientStorageError


def test_unsaved_message_needs_status_507() -> None:
    error = error_from_answer(409, _body(message="applied, not saved yet"))

    assert type(error) is ConflictError


def test_field_can_be_absent() -> None:
    error = error_from_answer(422, _body(code="validationFailed", message="bad"))

    assert error.field is None
    assert str(error) == "HTTP 422 validationFailed: bad"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html><body>Not found</body></html>",
        b"\xff\xfe\x00",
        b"{",
        b"null",
        b"[]",
        b'"error"',
        b"{}",
        b'{"ok":false}',
        b'{"error":null}',
        b'{"error":"restore failed"}',
        b'{"error":["notFound"]}',
        b"[" * 100_000,
    ],
)
@pytest.mark.parametrize(
    ("status", "expected"),
    [(404, NotFoundError), (503, UnavailableError), (507, InsufficientStorageError)],
)
def test_body_without_error_object_is_mapped_by_status(
    content: bytes, status: int, expected: type[ApiError]
) -> None:
    error = error_from_answer(status, content)

    assert type(error) is expected
    assert (error.code, error.message, error.field) == (None, None, None)
    assert str(error) == f"HTTP {status}"


@pytest.mark.parametrize("value", [None, 1, True, ["a"], {"a": "b"}])
def test_values_that_are_no_text_are_ignored(value: object) -> None:
    error = error_from_answer(503, _body(code=value, message=value, field=value))

    assert type(error) is UnavailableError
    assert (error.code, error.message, error.field) == (None, None, None)


def test_other_parts_of_the_body_are_not_kept() -> None:
    content = json.dumps(
        {"error": {"code": "notFound", "extra": "hidden-value"}, "echo": "hidden-value"}
    ).encode()

    error = error_from_answer(404, content)

    assert "hidden-value" not in repr(vars(error))
    assert "hidden-value" not in repr(error.args)
    assert error.__cause__ is None
    assert error.__context__ is None
