"""Tests for the request that restores a backup and the reading of its answer."""

import json
from typing import Any

import pytest

from awtrixng import (
    AuthenticationError,
    BadRequestError,
    ConfirmationRequiredError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RestoreRejectedError,
)
from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import BodyLimit, FilePart, read_answer
from awtrixng._requests.errors import error_from_answer
from awtrixng._requests.maintenance import _reject_restore, restore_backup
from awtrixng.exceptions import ApiError
from awtrixng.models.base import UNSET
from awtrixng.models.restore import RestoreResult

# A text that is no real entry name, and that no other value of a test holds.
_MARK = "RESTOREREQ-5520-fh"
_ZIP = b"PK\x03\x04" + _MARK.encode()
_APPLIED = {
    "wifi": 0,
    "system": 1,
    "settings": 1,
    "appLoop": 1,
    "radioStations": 0,
    "icons": 2,
    "iconOrigins": 0,
    "melodies": 0,
    "palettes": 0,
    "mp3": 0,
    "scripts": 0,
    "skipped": 1,
}


def _answer(**changes: Any) -> bytes:
    body = {
        "ok": True,
        "applied": _APPLIED,
        "warnings": [f"skipped unknown entry '{_MARK}.bin'"],
    } | changes
    return json.dumps(body).encode()


def _rejection(**changes: Any) -> bytes:
    return _answer(ok=False, error="truncated archive", **changes)


def _read(status: int, content: bytes) -> RestoreResult:
    return read_answer(
        restore_backup(_ZIP, "backup.zip", confirm=True), status, {}, content
    )


def _raised(status: int, content: bytes) -> ApiError:
    with pytest.raises(ApiError) as caught:
        _read(status, content)
    return caught.value


def test_the_request_is_a_post_of_one_file_in_the_field_file() -> None:
    operation = restore_backup(_ZIP, "backup.zip", confirm=True)

    assert operation.method == "POST"
    assert operation.path == "/api/v1/restore"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == (FilePart("file", "backup.zip", _ZIP, "application/zip"),)
    assert operation.success == {200}
    assert operation.requires is None
    assert operation.timeout is None
    assert operation.body_limit is BodyLimit.NONE
    assert operation.drops_capabilities is True
    assert operation.map_error is _reject_restore


def test_the_multipart_body_is_exactly_this_with_a_fixed_boundary() -> None:
    operation = restore_backup(_ZIP, "my backup.zip", confirm=True)

    body, content_type = encode_multipart(operation.files, lambda: "BOUNDARY")

    assert content_type == "multipart/form-data; boundary=BOUNDARY"
    assert body == (
        b"--BOUNDARY\r\n"
        b'Content-Disposition: form-data; name="file"; filename="my backup.zip"\r\n'
        b"Content-Type: application/zip\r\n\r\n" + _ZIP + b"\r\n--BOUNDARY--\r\n"
    )


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_bytes_like_data_is_sent_as_bytes(kind: Any) -> None:
    operation = restore_backup(kind(_ZIP), "backup.zip", confirm=True)

    (part,) = operation.files
    assert type(part.content) is bytes
    assert part.content == _ZIP


def test_the_data_is_copied_so_that_a_later_change_is_not_sent() -> None:
    data = bytearray(_ZIP)
    operation = restore_backup(data, "backup.zip", confirm=True)
    data[:] = b"changed afterwards"

    assert operation.files[0].content == _ZIP


def test_the_data_is_not_checked_and_not_limited() -> None:
    assert restore_backup(b"", "b.zip", confirm=True).files[0].content == b""
    big = restore_backup(b"\x00" * (9 * 1024 * 1024), "b.zip", confirm=True)
    assert len(big.files[0].content) == 9 * 1024 * 1024


@pytest.mark.parametrize(
    "name", ["backup.zip", "a b.zip", "x", "ä\U0001f600.zip", "x" * 300]
)
def test_a_name_that_can_be_sent_is_sent(name: str) -> None:
    assert restore_backup(_ZIP, name, confirm=True).files[0].filename == name


@pytest.mark.parametrize(
    "confirm", [{}, False, None, 1, "yes", "True", [True], 1.0, object()]
)
def test_only_true_confirms(confirm: Any) -> None:
    with pytest.raises(
        ConfirmationRequiredError, match=r"Restoring a backup.*confirm=True"
    ):
        restore_backup(_ZIP, "backup.zip", confirm=confirm)


def test_the_default_does_not_confirm() -> None:
    with pytest.raises(ConfirmationRequiredError):
        restore_backup(_ZIP, "backup.zip")


def test_confirm_can_only_be_given_by_keyword() -> None:
    with pytest.raises(TypeError):
        restore_backup(_ZIP, "backup.zip", True)  # type: ignore[call-arg]


def test_the_confirmation_is_asked_before_the_data_is_looked_at() -> None:
    with pytest.raises(ConfirmationRequiredError):
        restore_backup("not bytes", 5, confirm=False)  # type: ignore[arg-type]


@pytest.mark.parametrize("data", ["text", None, 5, ["a"], {"a": 1}, object(), 1.5])
def test_data_of_another_type_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match=r"data must be bytes"):
        restore_backup(data, "backup.zip", confirm=True)


@pytest.mark.parametrize(
    "name",
    ["", "a\nb.zip", "a\x00.zip", 'a"b.zip', "a\\b.zip", "a\x7f.zip", "\ud800.zip"],
)
def test_a_name_that_cannot_be_sent_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match=r"file name"):
        restore_backup(_ZIP, name, confirm=True)


@pytest.mark.parametrize("name", [None, 5, b"backup.zip", ["a"], object()])
def test_a_name_that_is_no_text_is_refused(name: Any) -> None:
    with pytest.raises(ValueError, match=r"filename must be a str"):
        restore_backup(_ZIP, name, confirm=True)


@pytest.mark.parametrize(
    ("data", "name"),
    [
        ("text", "backup.zip"),
        (f"{_MARK}".encode(), 'a"b' + _MARK),
        (f"{_MARK}".encode(), _MARK + "\n"),
        (_MARK, "backup.zip"),
        (f"{_MARK}".encode(), 5),
    ],
)
def test_no_message_holds_the_data_or_the_name(data: Any, name: Any) -> None:
    with pytest.raises(ValueError) as caught:
        restore_backup(data, name, confirm=True)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


def test_the_request_does_not_show_the_data() -> None:
    operation = restore_backup(_ZIP, "backup.zip", confirm=True)

    assert _MARK not in repr(operation)
    assert _MARK not in repr(operation.files)
    assert _MARK not in str(operation)


# The answer.


def test_an_answer_that_succeeded_is_a_result() -> None:
    result = _read(200, _answer())

    assert isinstance(result, RestoreResult)
    assert result.ok is True
    assert result.error is None
    assert (result.applied.settings, result.applied.icons, result.applied.skipped) == (
        1,
        2,
        1,
    )
    assert result.applied.app_loop == 1
    assert result.warnings == [f"skipped unknown entry '{_MARK}.bin'"]


def test_an_answer_with_unknown_keys_is_kept() -> None:
    result = _read(200, _answer(note="x", applied=_APPLIED | {"fonts": 4}))

    assert result.model_extra == {"note": "x"}
    assert result.applied.model_extra == {"fonts": 4}


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"null",
        b'"ok"',
        b"{}",
        b'{"applied":{}}',
        _answer(ok=False),
        _answer(ok=False, error="reason"),
        _answer(ok=1),
        _answer(ok="true"),
        _answer(ok=None),
        _answer(applied=[]),
        _answer(applied={"icons": -1}),
        _answer(applied={"icons": "2"}),
        _answer(applied={"icons": 1.5}),
        _answer(applied={"icons": True}),
        _answer(warnings="none"),
        _answer(warnings=[1]),
        _answer(error=5),
    ],
)
def test_an_answer_that_is_not_a_result_that_succeeded_raises(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        _read(200, content)

    assert _MARK not in str(caught.value)


def test_a_rejected_backup_raises_with_the_result() -> None:
    error = _raised(400, _rejection())

    assert type(error) is RestoreRejectedError
    assert isinstance(error, BadRequestError)
    assert error.status == 400
    assert error.code is None
    assert error.message == "truncated archive"
    assert isinstance(error, RestoreRejectedError)
    assert error.result.ok is False
    assert error.result.error == "truncated archive"
    assert error.result.applied.settings == 1
    assert error.result.applied.icons == 2
    assert error.result.warnings == [f"skipped unknown entry '{_MARK}.bin'"]
    assert str(error) == "HTTP 400: truncated archive"


def test_a_rejection_shows_no_warning_in_its_text_or_repr() -> None:
    error = _raised(400, _rejection())

    assert isinstance(error, RestoreRejectedError)
    for shown in (str(error), repr(error), repr(error.result), str(error.result)):
        assert _MARK not in shown


def test_a_rejection_without_applied_and_warnings_is_one() -> None:
    error = _raised(400, b'{"ok":false,"error":"not a zip"}')

    assert isinstance(error, RestoreRejectedError)
    assert error.result.applied.skipped is None
    assert error.result.warnings == []


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"{}",
        b'{"error":{"code":"badRequest","message":"no file received"}}',
        b'{"ok":false}',
        b'{"ok":false,"error":null}',
        b'{"ok":false,"error":5}',
        b'{"ok":false,"error":["a"]}',
        b'{"ok":true,"error":"reason"}',
        b'{"ok":"false","error":"reason"}',
        b'{"ok":0,"error":"reason"}',
        b'{"error":"reason"}',
        _rejection(applied=[]),
        _rejection(applied={"icons": -1}),
        _rejection(warnings=[1]),
    ],
)
def test_any_other_400_stays_a_bad_request(content: bytes) -> None:
    error = _raised(400, content)

    assert type(error) is BadRequestError
    assert not isinstance(error, RestoreRejectedError)


def test_the_400_with_the_usual_body_keeps_its_code_and_message() -> None:
    error = _raised(
        400, b'{"error":{"code":"badRequest","message":"no file received"}}'
    )

    assert (error.code, error.message) == ("badRequest", "no file received")


def test_the_hook_returns_none_for_what_is_no_rejection() -> None:
    assert _reject_restore(400, {}, b"not json") is None
    assert _reject_restore(400, {}, b'{"ok":false}') is None
    assert _reject_restore(400, {}, _answer()) is None
    assert _reject_restore(413, {}, _rejection()) is None
    assert _reject_restore(200, {}, _rejection()) is None
    assert isinstance(_reject_restore(400, {}, _rejection()), RestoreRejectedError)


@pytest.mark.parametrize("status", [401, 403, 404, 405, 409, 413, 422, 500, 503, 507])
def test_a_rejection_body_is_only_read_for_a_400(status: int) -> None:
    error = _raised(status, _rejection())

    assert not isinstance(error, RestoreRejectedError)
    assert error.status == status


def test_a_413_with_ok_false_stays_a_payload_too_large_error() -> None:
    error = _raised(413, _rejection())

    assert type(error) is PayloadTooLargeError


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (
            401,
            b'{"error":{"code":"unauthorized","message":"authentication required"}}',
            AuthenticationError,
        ),
        (
            403,
            b'{"error":{"code":"forbiddenOrigin","message":"only from this page"}}',
            ForbiddenError,
        ),
        (
            404,
            b'{"error":{"code":"notFound","message":"unknown route"}}',
            NotFoundError,
        ),
        (
            405,
            b'{"error":{"code":"methodNotAllowed","message":"allowed: POST"}}',
            ApiError,
        ),
        (
            413,
            b'{"error":{"code":"payloadTooLarge","message":"body exceeds"}}',
            PayloadTooLargeError,
        ),
        (503, b'{"error":{"code":"serviceBusy","message":"busy"}}', DeviceBusyError),
        (
            507,
            b'{"error":{"code":"insufficientStorage","message":"restored, not saved yet"}}',
            NotPersistedError,
        ),
        (
            507,
            b'{"error":{"code":"insufficientStorage","message":"no room left"}}',
            InsufficientStorageError,
        ),
    ],
)
def test_the_other_errors_are_mapped_as_usual(
    status: int, body: bytes, expected: type[ApiError]
) -> None:
    error = _raised(status, body)

    assert type(error) is expected
    assert error.status == status
    assert str(error) == str(error_from_answer(status, body))


def test_not_persisted_is_an_insufficient_storage_error() -> None:
    error = _raised(
        507,
        b'{"error":{"code":"insufficientStorage","message":"restored, not saved yet"}}',
    )

    assert isinstance(error, InsufficientStorageError)
