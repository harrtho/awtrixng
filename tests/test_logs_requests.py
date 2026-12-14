"""Tests for the request that reads a page of the log."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
)
from awtrixng._requests.base import read_answer
from awtrixng._requests.logs import get_logs
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.logs import LogPage

_MARK = "LOGMARK-4417-wz"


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


def _page(*lines: str, newest: int | None = None) -> bytes:
    return json.dumps({"next": newest or len(lines), "lines": list(lines)}).encode()


def test_the_request_is_a_get_without_a_query_or_a_body() -> None:
    operation = get_logs()
    arguments = request_arguments(_config(), operation)

    assert operation.method == "GET"
    assert operation.path == "/api/v1/logs"
    assert arguments["params"] is None
    assert arguments["content"] is None
    assert arguments["url"] == "http://clock.invalid:80/api/v1/logs"


@pytest.mark.parametrize(
    ("after", "query"), [(1, "1"), (40, "40"), (2**32 - 1, "4294967295")]
)
def test_a_number_above_zero_is_sent_as_a_query(after: int, query: str) -> None:
    operation = get_logs(after)

    assert dict(operation.query) == {"after": query}


def test_zero_is_sent_without_a_query() -> None:
    assert dict(get_logs(0).query) == {}


def test_the_request_needs_and_drops_no_capability() -> None:
    operation = get_logs()

    assert operation.requires is None
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_timeout_of_an_attempt_is_used() -> None:
    assert get_logs(timeout=2.5).timeout == 2.5
    assert get_logs().timeout is None


@pytest.mark.parametrize(
    "after",
    [True, False, 1.0, 0.5, "1", "", None, b"1", [1], -1, -(2**40), 2**32, 2**64],
)
def test_an_after_that_cannot_be_used_raises_value_error(after: Any) -> None:
    with pytest.raises(ValueError, match="after"):
        get_logs(after)


def test_the_message_shows_no_value() -> None:
    for value in (f"{_MARK}", -987654321, 2**40 + 12345):
        with pytest.raises(ValueError, match="after") as caught:
            get_logs(value)  # type: ignore[arg-type]

        assert str(value) not in str(caught.value)


def test_an_answer_is_read_as_a_page() -> None:
    page = read_answer(get_logs(), 200, {}, _page("a", "b", newest=9))

    assert isinstance(page, LogPage)
    assert (page.next, page.lines, page.first) == (9, ["a", "b"], 8)


def test_an_empty_page_is_read() -> None:
    page = read_answer(get_logs(), 200, {}, _page(newest=0))

    assert (page.next, page.lines) == (0, [])


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"null",
        b'{"next": 1}',
        b'{"lines": []}',
        b'{"next": "1", "lines": ["a"]}',
        b'{"next": 1, "lines": "a"}',
        b'{"next": 1, "lines": [1]}',
        b'{"next": 1, "lines": ["a", "b"]}',
        b'{"next": -1, "lines": []}',
        b'{"next": 4294967296, "lines": []}',
    ],
)
def test_an_answer_that_is_not_valid_raises_invalid_response_error(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(get_logs(), 200, {}, content)


def test_the_error_of_an_invalid_answer_shows_no_line() -> None:
    content = json.dumps({"next": 1, "lines": [_MARK, _MARK]}).encode()

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_logs(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ or caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internal", ApiError),
    ],
)
def test_an_error_answer_raises_its_error(
    status: int, code: str, error: type[Exception]
) -> None:
    body = {"error": {"code": code, "message": "reason"}}

    with pytest.raises(error):
        read_answer(get_logs(), status, {}, json.dumps(body).encode())


def test_a_success_status_other_than_200_is_no_answer() -> None:
    with pytest.raises(ApiError):
        read_answer(get_logs(), 204, {}, b"")
