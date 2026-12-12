"""Tests for the request that installs a script."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    ScriptError,
    ScriptErrorInfo,
    ScriptResult,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.limits import SizeCheck, check_size
from awtrixng._requests.scripts import install_script
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_SOURCE = "class Tiny\nend\nreturn Tiny()\n"
_RESERVED = ["active", "next", "previous", "order"]


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def test_the_request_is_a_put_with_the_source_as_its_body() -> None:
    operation = install_script("clock", _SOURCE)

    assert operation.method == "PUT"
    assert operation.path == "/api/v1/apps/script/clock"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.files == ()
    assert operation.content is not None
    assert operation.content.data == _SOURCE.encode()
    assert operation.requires is None
    assert operation.timeout is None
    assert dict(operation.headers) == {}


def test_the_body_and_the_type_are_exactly_these() -> None:
    arguments = request_arguments(_config(), install_script("clock", _SOURCE))

    assert arguments["method"] == "PUT"
    assert arguments["content"] == _SOURCE.encode()
    assert arguments["headers"] == {"Content-Type": "text/plain; charset=utf-8"}
    assert arguments["params"] is None


@pytest.mark.parametrize(
    "source",
    [
        "no newline",
        "with newline\n",
        "crlf\r\nlines\r\n",
        "lone\rcr",
        "﻿with a byte order mark",
        "grüße € \U0001f600 \U00010348",
        "tab\there and nul\x00there",
        "  \n  ",
        "",
    ],
)
def test_the_text_is_sent_as_utf8_and_not_changed(source: str) -> None:
    arguments = request_arguments(_config(), install_script("clock", source))

    assert arguments["content"] == source.encode("utf-8")


def test_a_byte_order_mark_is_not_added_or_removed() -> None:
    plain = request_arguments(_config(), install_script("clock", "a"))["content"]
    marked = request_arguments(_config(), install_script("clock", "﻿a"))["content"]

    assert plain == b"a"
    assert marked == b"\xef\xbb\xbfa"


def test_an_empty_source_is_left_to_the_clock() -> None:
    operation = install_script("clock", "")

    assert operation.content is not None
    assert operation.content.data == b""


def test_there_is_no_limit_of_the_size() -> None:
    assert install_script("clock", "a").body_limit is BodyLimit.NONE

    size = 9 * 1024 * 1024
    operation = install_script("clock", "-" * size)
    arguments = request_arguments(_config(), operation)

    assert arguments["content"] is not None
    assert len(arguments["content"]) == size
    assert check_size(operation.body_limit, size) is SizeCheck.SEND


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        install_script(name, _SOURCE)


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "a/b",
        "a b",
        "a.b",
        "ä",
        "a" * 33,
        "a\n",
        "a\ud800",
        None,
        1,
        b"a",
    ],
)
def test_a_name_that_is_refused_is_never_sent(name: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        install_script(name, _SOURCE)


@pytest.mark.parametrize("source", [None, 1, b"class A", bytearray(b"a"), ["a"]])
def test_a_source_that_is_no_text_is_refused(source: Any) -> None:
    with pytest.raises(ValueError, match="a source must be a str"):
        install_script("clock", source)


@pytest.mark.parametrize("source", ["a\ud800", "\udfff", _SECRET + "\ud800" + _SECRET])
def test_a_source_that_cannot_be_written_as_utf8_is_refused(source: str) -> None:
    with pytest.raises(ValueError, match="not valid text") as caught:
        install_script("clock", source)

    assert _SECRET not in str(caught.value)
    assert _SECRET not in repr(caught.value)


@pytest.mark.parametrize(
    ("name", "source"),
    [
        (_SECRET + "/x", _SOURCE),
        (_SECRET + "\ud800", _SOURCE),
        ("clock", _SECRET + "\ud800"),
        ("clock", None),
        (None, _SECRET),
    ],
)
def test_no_message_holds_the_name_or_the_source(name: Any, source: Any) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        install_script(name, source)

    assert _SECRET not in str(caught.value)


def _answer(error: object = None, **more: object) -> bytes:
    return json.dumps({"ok": True, "name": "clock", "error": error, **more}).encode()


def test_a_script_that_works_has_no_error() -> None:
    result = read_answer(install_script("clock", _SOURCE), 200, {}, _answer())

    assert isinstance(result, ScriptResult)
    assert result.ok is True
    assert result.name == "clock"
    assert result.error is None
    result.raise_for_error()


def test_a_script_with_an_error_is_a_result_and_not_an_exception() -> None:
    answer = _answer({"message": "syntax_error: expected ')'", "line": 3})

    result = read_answer(install_script("clock", _SOURCE), 200, {}, answer)

    assert result.error == ScriptErrorInfo(message="syntax_error: expected ')'", line=3)
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert (raised.value.message, raised.value.line, raised.value.hook) == (
        "syntax_error: expected ')'",
        3,
        None,
    )


def test_the_hook_of_an_error_is_kept() -> None:
    answer = _answer({"message": "attribute_error", "line": 4, "hook": "setup"})

    result = read_answer(install_script("clock", _SOURCE), 200, {}, answer)

    assert result.error == ScriptErrorInfo(
        message="attribute_error", line=4, hook="setup"
    )


def test_an_answer_without_an_error_key_is_a_script_that_works() -> None:
    answer = b'{"ok":true,"name":"clock"}'

    result = read_answer(install_script("clock", _SOURCE), 200, {}, answer)

    assert result.error is None


def test_unknown_keys_of_the_answer_are_kept() -> None:
    result = read_answer(install_script("clock", _SOURCE), 200, {}, _answer(added=1))

    assert result.model_extra == {"added": 1}


@pytest.mark.parametrize(
    "content",
    [
        b'{"name":"clock","error":null}',
        b'{"ok":true,"error":null}',
        b'{"ok":true,"name":5}',
        b'{"ok":true,"name":"clock","error":"x"}',
        b'{"ok":true}',
        b'{"ok":true}x',
        b"{}",
        b"[]",
        b"null",
        b"",
        b"class A\nend",
    ],
)
def test_an_answer_that_is_no_script_result_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(install_script("clock", _SOURCE), 200, {}, content)


def test_an_invalid_answer_does_not_show_its_content() -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(
            install_script("clock", _SOURCE),
            200,
            {},
            b'{"ok":true,"name":"' + _SECRET.encode() + b'","error":5}',
        )

    assert _SECRET not in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
def test_an_error_answer_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(install_script("clock", _SOURCE), status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


def test_an_empty_source_that_the_clock_refuses_names_the_field_source() -> None:
    body = _error("validationFailed", "body must be the script", "source")

    with pytest.raises(InvalidValueError) as raised:
        read_answer(install_script("clock", ""), 422, {}, body)

    assert raised.value.field == "source"
    assert raised.value.message == "body must be the script"


def test_a_name_of_a_built_in_app_names_the_field_name() -> None:
    body = _error("validationFailed", "'Time' is a built-in app", "name")

    with pytest.raises(InvalidValueError) as raised:
        read_answer(install_script("Time", _SOURCE), 422, {}, body)

    assert raised.value.field == "name"


def test_an_answer_of_415_without_a_body_is_an_api_error() -> None:
    with pytest.raises(ApiError) as raised:
        read_answer(install_script("clock", _SOURCE), 415, {}, b"")

    assert type(raised.value) is ApiError
    assert raised.value.status == 415
    assert raised.value.code is None


def test_a_full_memory_is_insufficient_storage() -> None:
    body = _error("insufficientStorage", "source over 1000 bytes", "source")

    with pytest.raises(InsufficientStorageError) as raised:
        read_answer(install_script("clock", _SOURCE), 507, {}, body)

    assert not isinstance(raised.value, NotPersistedError)
    assert raised.value.field == "source"


def test_a_script_that_is_not_saved_yet_is_not_persisted() -> None:
    body = _error("insufficientStorage", "the script is not saved yet")

    with pytest.raises(NotPersistedError):
        read_answer(install_script("clock", _SOURCE), 507, {}, body)
