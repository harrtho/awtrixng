"""Tests for the request that reads the source of a script."""

from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.scripts import get_script_source
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_RESERVED = ["active", "next", "previous", "order"]


def _error(code: str, message: str = "reason") -> bytes:
    return b'{"error":{"code":"%s","message":"%s"}}' % (code.encode(), message.encode())


def test_the_request_is_a_get_without_a_body_and_a_query() -> None:
    operation = get_script_source("clock")

    assert operation.method == "GET"
    assert operation.path == "/api/v1/apps/script/clock"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None
    assert operation.timeout is None


def test_the_content_is_asked_for_as_it_is_stored() -> None:
    assert dict(get_script_source("clock").headers) == {"Accept-Encoding": "identity"}


@pytest.mark.parametrize("name", ["a", "Z", "My_App-2", "Active", "a" * 32, "0"])
def test_a_valid_name_is_the_last_segment_of_the_path(name: str) -> None:
    assert get_script_source(name).path == f"/api/v1/apps/script/{name}"


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused_before_anything_is_sent(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        get_script_source(name)


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "a/b",
        "../a",
        "a\\b",
        "a b",
        "a.b",
        "a?b",
        "a#b",
        "a%2Fb",
        "ä",
        "a" * 33,
        "a\n",
        "a\x00",
        "a\ud800",
        None,
        1,
        b"clock",
        ["clock"],
    ],
)
def test_a_hostile_name_is_refused(name: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        get_script_source(name)


@pytest.mark.parametrize(
    "name",
    [
        _SECRET + "/x",
        _SECRET + "..",
        _SECRET + " ",
        _SECRET + "\n",
        _SECRET + "\ud800",
        _SECRET + "a" * 33,
        "/" + _SECRET,
    ],
)
def test_no_message_holds_the_name(name: str) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        get_script_source(name)

    assert _SECRET not in str(caught.value)


@pytest.mark.parametrize(
    "source",
    [
        "class A\nend\nreturn A()\n",
        "no newline at the end",
        "crlf\r\nlines\r\n",
        "lone\rcr",
        "﻿with a byte order mark",
        "grüße € \U0001f600 \U00010348",
        "tab\there and nul\x00there",
        "  \n",
        "",
    ],
)
def test_the_text_is_returned_exactly_as_sent(source: str) -> None:
    operation = get_script_source("clock")
    headers = {"content-type": "text/plain"}

    assert read_answer(operation, 200, headers, source.encode()) == source


def test_the_type_of_the_answer_is_not_looked_at() -> None:
    operation = get_script_source("clock")

    for headers in ({}, {"content-type": "application/json"}):
        assert read_answer(operation, 200, headers, b"{}") == "{}"


def test_a_source_that_looks_like_json_is_not_read() -> None:
    assert read_answer(get_script_source("clock"), 200, {}, b'{"ok":true}') == (
        '{"ok":true}'
    )


@pytest.mark.parametrize("content", [b"-- \xff\xfe\n", b"\x1f\x8b\x08\x00", b"\xc3"])
def test_a_source_that_is_no_utf8_is_refused_without_its_content(
    content: bytes,
) -> None:
    secret = _SECRET.encode() + content

    with pytest.raises(InvalidResponseError) as error:
        read_answer(get_script_source("clock"), 200, {}, secret)

    assert _SECRET not in str(error.value)
    assert "clock" in str(error.value)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
        (503, "unavailable", UnavailableError),
        (503, "serviceBusy", DeviceBusyError),
        (500, "internalError", ApiError),
    ],
)
def test_an_error_answer_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(get_script_source("clock"), status, {}, _error(code))

    assert raised.value.status == status
    assert raised.value.code == code


def test_a_missing_script_says_so() -> None:
    with pytest.raises(NotFoundError) as raised:
        read_answer(
            get_script_source("clock"), 404, {}, _error("notFound", "no such script")
        )

    assert raised.value.message == "no such script"
