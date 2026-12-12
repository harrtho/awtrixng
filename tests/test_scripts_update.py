"""Tests for the request that updates a script only if it has not changed."""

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
    PayloadTooLargeError,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, Requirement, read_answer
from awtrixng._requests.limits import SizeCheck, check_size
from awtrixng._requests.scripts import update_script
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_SOURCE = "class Tiny\nend\nreturn Tiny()\n"
_EXPECTED = "class Old\nend\nreturn Old()\n"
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


def _body(source: str, expected_source: str | None) -> bytes:
    arguments = request_arguments(
        _config(), update_script("clock", source, expected_source=expected_source)
    )
    content = arguments["content"]
    assert isinstance(content, bytes)
    return content


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def test_the_request_is_a_put_with_a_json_body() -> None:
    operation = update_script("clock", _SOURCE, expected_source=_EXPECTED)

    assert operation.method == "PUT"
    assert operation.path == "/api/v1/apps/script-update/clock"
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert operation.json_body == {"expected_source": _EXPECTED, "source": _SOURCE}
    assert operation.timeout is None
    assert dict(operation.headers) == {}


def test_the_body_and_the_type_are_exactly_these() -> None:
    arguments = request_arguments(
        _config(), update_script("clock", "b", expected_source="a")
    )

    assert arguments["method"] == "PUT"
    assert arguments["content"] == b'{"expected_source":"a","source":"b"}'
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert arguments["params"] is None


def test_no_expected_source_is_sent_as_null_and_the_key_stays() -> None:
    assert _body("b", None) == b'{"expected_source":null,"source":"b"}'


def test_an_empty_expected_source_is_not_null() -> None:
    assert _body("b", "") == b'{"expected_source":"","source":"b"}'


def test_the_key_of_the_expected_source_is_the_first_one() -> None:
    body = _body(_SOURCE, _EXPECTED)

    assert list(json.loads(body)) == ["expected_source", "source"]


def test_text_that_is_not_ascii_is_not_escaped() -> None:
    body = _body("grüße € \U0001f600", "é \U00010348")

    assert (
        body
        == '{"expected_source":"é \U00010348","source":"grüße € \U0001f600"}'.encode()
    )
    assert b"\\u" not in body


@pytest.mark.parametrize(
    "text",
    [
        "no newline",
        "with newline\n",
        "crlf\r\nlines\r\n",
        "lone\rcr",
        "﻿with a byte order mark",
        "tab\there and nul\x00there",
        'quote " and backslash \\ and slash /',
        "  \n  ",
        "",
    ],
)
def test_both_texts_are_sent_unchanged(text: str) -> None:
    body = json.loads(_body(text, text))

    assert body == {"expected_source": text, "source": text}


def test_the_expected_source_is_required() -> None:
    with pytest.raises(TypeError, match="expected_source"):
        update_script("clock", _SOURCE)  # type: ignore[call-arg]


def test_the_expected_source_cannot_be_given_by_position() -> None:
    with pytest.raises(TypeError):
        update_script("clock", _SOURCE, _EXPECTED)  # type: ignore[call-arg]


def test_the_clock_must_report_the_capability_of_the_update() -> None:
    operation = update_script("clock", _SOURCE, expected_source=None)

    assert operation.requires == Requirement(
        "the conditional update of a script", flags=frozenset({"scriptUpdates"})
    )
    assert operation.requires.platforms == frozenset()


def test_there_is_no_limit_of_the_size_and_a_large_body_is_not_refused() -> None:
    assert update_script("a", "a", expected_source=None).body_limit is BodyLimit.NONE

    size = 3 * 1024 * 1024
    operation = update_script("clock", "-" * size, expected_source="+" * size)
    arguments = request_arguments(_config(), operation)

    assert arguments["content"] is not None
    assert len(arguments["content"]) > 2 * size
    assert check_size(operation.body_limit, len(arguments["content"])) is SizeCheck.SEND


def test_the_body_is_given_as_json_and_not_as_raw_content() -> None:
    operation = update_script("clock", _SOURCE, expected_source=None)

    assert operation.json_body is not UNSET
    assert operation.content is None


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        update_script(name, _SOURCE, expected_source=None)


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
        update_script(name, _SOURCE, expected_source=None)


@pytest.mark.parametrize("name", ["a", "A", "_", "-", "a" * 32, "Time", "a-b_9"])
def test_a_name_of_the_rule_is_taken(name: str) -> None:
    operation = update_script(name, _SOURCE, expected_source=None)

    assert operation.path == f"/api/v1/apps/script-update/{name}"


@pytest.mark.parametrize("source", [None, 1, b"class A", bytearray(b"a"), ["a"]])
def test_a_source_that_is_no_text_is_refused(source: Any) -> None:
    with pytest.raises(ValueError, match="a source must be a str"):
        update_script("clock", source, expected_source=None)


@pytest.mark.parametrize("expected", [1, b"class A", bytearray(b"a"), ["a"], True])
def test_an_expected_source_that_is_no_text_is_refused(expected: Any) -> None:
    with pytest.raises(ValueError, match="an expected source must be a str"):
        update_script("clock", _SOURCE, expected_source=expected)


@pytest.mark.parametrize("text", ["a\ud800", "\udfff", _SECRET + "\ud800" + _SECRET])
def test_a_lone_surrogate_is_refused_in_either_text(text: str) -> None:
    with pytest.raises(ValueError, match="a source is not valid text") as source:
        update_script("clock", text, expected_source=None)
    with pytest.raises(ValueError, match="an expected source is not valid text") as old:
        update_script("clock", _SOURCE, expected_source=text)

    for caught in (source, old):
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


@pytest.mark.parametrize(
    ("name", "source", "expected"),
    [
        (_SECRET + "/x", _SOURCE, None),
        (_SECRET + "\ud800", _SOURCE, None),
        ("clock", _SECRET + "\ud800", None),
        ("clock", _SOURCE, _SECRET + "\ud800"),
        ("clock", None, _SECRET),
        ("clock", _SOURCE, 5),
        (None, _SECRET, _SECRET),
    ],
)
def test_no_message_holds_the_name_or_a_text(
    name: Any, source: Any, expected: Any
) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        update_script(name, source, expected_source=expected)

    assert _SECRET not in str(caught.value)


def test_the_name_is_checked_before_the_texts() -> None:
    with pytest.raises(ValueError, match="reserved"):
        update_script("order", "a\ud800", expected_source="b\ud800")


def test_the_expected_source_is_checked_before_the_source() -> None:
    with pytest.raises(ValueError, match="an expected source is not valid text"):
        update_script("clock", "a\ud800", expected_source="b\ud800")
    with pytest.raises(ValueError, match="an expected source must be a str"):
        update_script("clock", 1, expected_source=2)  # type: ignore[arg-type]


# The answer.


def test_the_answer_is_ok_and_the_result_is_none() -> None:
    operation = update_script("clock", _SOURCE, expected_source=None)

    assert read_answer(operation, 200, {}, b'{"ok":true}') is None


@pytest.mark.parametrize(
    "content",
    [
        b'{"ok":false}',
        b"{}",
        b"[]",
        b"null",
        b"",
        b'{"ok":true}x',
        b'{"ok":"true"}',
        b"class A\nend",
    ],
)
def test_an_answer_that_is_not_ok_is_invalid(content: bytes) -> None:
    operation = update_script("clock", _SOURCE, expected_source=None)

    with pytest.raises(InvalidResponseError):
        read_answer(operation, 200, {}, content)


def test_an_answer_with_more_keys_is_taken() -> None:
    operation = update_script("clock", _SOURCE, expected_source=None)

    assert read_answer(operation, 200, {}, b'{"ok":true,"added":1}') is None


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptChanged", ConflictError),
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
    operation = update_script("clock", _SOURCE, expected_source=_EXPECTED)

    with pytest.raises(expected) as raised:
        read_answer(operation, status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


def test_a_conflict_is_a_plain_conflict_error_with_its_code() -> None:
    operation = update_script("clock", _SOURCE, expected_source=_EXPECTED)

    with pytest.raises(ConflictError) as raised:
        read_answer(operation, 409, {}, _error("scriptChanged", "script changed"))

    assert raised.value.status == 409
    assert raised.value.code == "scriptChanged"
    assert raised.value.message == "script changed"
    assert raised.value.field is None


def test_a_rollback_is_an_invalid_value_with_the_message_of_the_clock() -> None:
    message = "syntax_error: expected ')' before 'end'; old version restored"

    with pytest.raises(InvalidValueError) as raised:
        read_answer(
            update_script("clock", _SOURCE, expected_source=_EXPECTED),
            422,
            {},
            _error("validationFailed", message),
        )

    assert raised.value.message == message
    assert raised.value.field is None


def test_a_name_of_a_built_in_app_names_the_field_name() -> None:
    body = _error("validationFailed", "'Time' is a built-in app", "name")

    with pytest.raises(InvalidValueError) as raised:
        read_answer(update_script("Time", _SOURCE, expected_source=None), 422, {}, body)

    assert raised.value.field == "name"


def test_the_message_of_an_error_never_holds_the_sent_text() -> None:
    operation = update_script("clock", _SECRET, expected_source=_SECRET)

    with pytest.raises(ConflictError) as raised:
        read_answer(operation, 409, {}, _error("scriptChanged", "script changed"))

    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value)
