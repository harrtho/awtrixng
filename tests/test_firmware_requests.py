"""Tests for the request that uploads a firmware and the reading of its answer."""

import json
from typing import Any

import pytest

from awtrixng import (
    AuthenticationError,
    BadRequestError,
    ConfirmationRequiredError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    PayloadTooLargeError,
)
from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import BodyLimit, FilePart, read_answer
from awtrixng._requests.errors import error_from_answer
from awtrixng._requests.firmware import update_firmware
from awtrixng.exceptions import ApiError
from awtrixng.models.base import UNSET

# A text that is no real firmware, and that no other value of a test holds.
_MARK = "FIRMWAREREQ-6631-gd"
_IMAGE = b"\x00\x01" + _MARK.encode()
_NAME = "firmware-awtrix-ng.bin"


def _read(status: int, content: bytes) -> None:
    read_answer(update_firmware(_IMAGE, _NAME, confirm=True), status, {}, content)


def _raised(status: int, content: bytes) -> ApiError:
    with pytest.raises(ApiError) as caught:
        _read(status, content)
    return caught.value


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_request_is_a_post_of_one_file_in_the_field_firmware() -> None:
    operation = update_firmware(_IMAGE, _NAME, confirm=True)

    assert operation.method == "POST"
    assert operation.path == "/update"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == (
        FilePart("firmware", _NAME, _IMAGE, "application/octet-stream"),
    )
    assert operation.success == {200}
    assert operation.requires is None
    assert operation.timeout is None
    assert operation.body_limit is BodyLimit.NONE
    assert operation.drops_capabilities is True
    assert operation.map_error is None


def test_the_multipart_body_is_exactly_this_with_a_fixed_boundary() -> None:
    operation = update_firmware(_IMAGE, "awtrix-ng-tc002.awup", confirm=True)

    body, content_type = encode_multipart(operation.files, lambda: "BOUNDARY")

    assert content_type == "multipart/form-data; boundary=BOUNDARY"
    assert body == (
        b"--BOUNDARY\r\n"
        b'Content-Disposition: form-data; name="firmware"; '
        b'filename="awtrix-ng-tc002.awup"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n"
        + _IMAGE
        + b"\r\n--BOUNDARY--\r\n"
    )


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_bytes_like_data_is_sent_as_bytes(kind: Any) -> None:
    operation = update_firmware(kind(_IMAGE), _NAME, confirm=True)

    (part,) = operation.files
    assert type(part.content) is bytes
    assert part.content == _IMAGE


def test_the_data_is_copied_so_that_a_later_change_is_not_sent() -> None:
    data = bytearray(_IMAGE)
    operation = update_firmware(data, _NAME, confirm=True)
    data[:] = b"changed afterwards"

    assert operation.files[0].content == _IMAGE


def test_the_data_is_not_checked_and_not_limited() -> None:
    assert update_firmware(b"", _NAME, confirm=True).files[0].content == b""
    big = update_firmware(b"\x00" * (9 * 1024 * 1024), _NAME, confirm=True)
    assert len(big.files[0].content) == 9 * 1024 * 1024


@pytest.mark.parametrize("name", [_NAME, "a b.bin", "x", "ä\U0001f600.bin", "x" * 300])
def test_a_name_that_can_be_sent_is_sent(name: str) -> None:
    assert update_firmware(_IMAGE, name, confirm=True).files[0].filename == name


@pytest.mark.parametrize(
    "confirm", [{}, False, None, 1, "yes", "True", [True], 1.0, object()]
)
def test_only_true_confirms(confirm: Any) -> None:
    with pytest.raises(
        ConfirmationRequiredError, match=r"Installing a firmware.*confirm=True"
    ):
        update_firmware(_IMAGE, _NAME, confirm=confirm)


def test_the_default_does_not_confirm() -> None:
    with pytest.raises(ConfirmationRequiredError):
        update_firmware(_IMAGE, _NAME)


def test_confirm_can_only_be_given_by_keyword() -> None:
    with pytest.raises(TypeError):
        update_firmware(_IMAGE, _NAME, True)  # type: ignore[call-arg]


def test_the_confirmation_is_asked_before_the_data_is_looked_at() -> None:
    with pytest.raises(ConfirmationRequiredError):
        update_firmware("not bytes", 5, confirm=False)  # type: ignore[arg-type]


@pytest.mark.parametrize("data", ["text", None, 5, ["a"], {"a": 1}, object(), 1.5])
def test_data_of_another_type_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match=r"data must be bytes"):
        update_firmware(data, _NAME, confirm=True)


@pytest.mark.parametrize(
    "name",
    ["", "a\nb.bin", "a\x00.bin", 'a"b.bin', "a\\b.bin", "a\x7f.bin", "\ud800.bin"],
)
def test_a_name_that_cannot_be_sent_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match=r"file name"):
        update_firmware(_IMAGE, name, confirm=True)


@pytest.mark.parametrize("name", [None, 5, b"fw.bin", ["a"], object()])
def test_a_name_that_is_no_text_is_refused(name: Any) -> None:
    with pytest.raises(ValueError, match=r"filename must be a str"):
        update_firmware(_IMAGE, name, confirm=True)


@pytest.mark.parametrize(
    ("data", "name"),
    [
        ("text", _NAME),
        (_MARK.encode(), 'a"b' + _MARK),
        (_MARK.encode(), _MARK + "\n"),
        (_MARK, _NAME),
        (_MARK.encode(), 5),
    ],
)
def test_no_message_holds_the_data_or_the_name(data: Any, name: Any) -> None:
    with pytest.raises(ValueError) as caught:
        update_firmware(data, name, confirm=True)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


def test_the_request_does_not_show_the_data() -> None:
    operation = update_firmware(_IMAGE, _NAME, confirm=True)

    assert _MARK not in repr(operation)
    assert _MARK not in repr(operation.files)
    assert _MARK not in str(operation)


# The answer.


@pytest.mark.parametrize(
    "content",
    [
        b'{"ok":true}',
        b'{"ok": true}',
        b'{"ok":true,"applying":true}',
        b'{"ok":true,"applying":false}',
        b'{"ok":true,"note":"x"}',
    ],
)
def test_an_answer_that_says_ok_succeeds(content: bytes) -> None:
    _read(200, content)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"null",
        b'"ok"',
        b"{}",
        b'{"ok":false}',
        b'{"ok":1}',
        b'{"ok":"true"}',
        b'{"ok":null}',
        b'{"applying":true}',
    ],
)
def test_an_answer_that_does_not_say_ok_raises(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        _read(200, content)


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (400, _error("badRequest"), BadRequestError),
        (400, _error("wrongChip"), BadRequestError),
        (400, _error("invalidPackage"), BadRequestError),
        (400, _error("wrongTarget"), BadRequestError),
        (401, _error("unauthorized"), AuthenticationError),
        (403, _error("forbiddenOrigin"), ForbiddenError),
        (409, _error("notNewer"), ConflictError),
        (409, _error("updateBusy"), ConflictError),
        (409, _error("insufficientStorage"), ConflictError),
        (413, _error("payloadTooLarge"), PayloadTooLargeError),
        (413, _error("insufficientMemory"), PayloadTooLargeError),
        (501, _error("notSupported"), ApiError),
        (507, _error("insufficientStorage"), InsufficientStorageError),
        (503, _error("serviceBusy"), DeviceBusyError),
    ],
)
def test_the_errors_are_mapped_as_usual(
    status: int, body: bytes, expected: type[ApiError]
) -> None:
    error = _raised(status, body)

    assert type(error) is expected
    assert error.status == status
    assert str(error) == str(error_from_answer(status, body))


def test_an_unsupported_upload_is_a_plain_api_error() -> None:
    error = _raised(501, _error("notSupported", "not available here"))

    assert type(error) is ApiError
    assert error.code == "notSupported"


@pytest.mark.parametrize("status", [201, 202, 204])
def test_another_success_status_is_not_a_success(status: int) -> None:
    with pytest.raises(ApiError) as error:
        _read(status, b'{"ok":true}')

    assert error.value.status == status
