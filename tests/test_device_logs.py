"""Tests for reading a page of the log with ``device.logs``."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    Capabilities,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    LogPage,
    RequestTimeout,
)
from tests.answers import LINUX_CAPABILITIES
from tests.clients import Connect, Handler, error_answer, resolve

_PATH = "/api/v1/logs"
_LOGIN = {"username": "admin", "password": "pass-word"}
_MARK = "LOGMARK-9203-hv"


def _body(*lines: str, newest: int | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "next": len(lines) if newest is None else newest,
        "lines": list(lines),
    } | extra


class _Clock:
    """A clock that answers the log. The last answer is given to all further ones."""

    def __init__(self, *answers: httpx.Response | dict[str, Any]) -> None:
        self.answers = list(answers) or [_body("12:00:00 a", "12:00:01 b")]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        given = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(given, httpx.Response):
            return given
        return httpx.Response(200, json=given)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


async def _logs(clock: Any, *arguments: object) -> LogPage:
    logs: Any = clock.client.device.logs
    return await resolve(logs(*arguments))


async def test_the_page_is_read(connect: Connect) -> None:
    handler = _Clock(_body("12:00:00 a", "12:00:01 b", newest=7))
    clock = connect(handler)

    page = await _logs(clock)

    assert isinstance(page, LogPage)
    assert (page.next, page.lines, page.first) == (7, ["12:00:00 a", "12:00:01 b"], 6)


async def test_the_request_is_a_get_without_a_query_for_zero(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await _logs(clock)

    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == b""
    assert request.headers["Authorization"].startswith("Basic ")


async def test_after_is_sent_as_a_query(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _logs(clock, 41)

    (request,) = handler.requests
    assert request.url.raw_path == f"{_PATH}?after=41".encode()


async def test_after_is_the_first_positional_argument_and_a_keyword(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    logs: Any = clock.client.device.logs

    await resolve(logs(after=3))
    await resolve(logs(5))

    assert [request.url.query for request in handler.requests] == [
        b"after=3",
        b"after=5",
    ]


async def test_an_empty_log_is_a_page_without_lines(connect: Connect) -> None:
    clock = connect(_Clock(_body()))

    page = await _logs(clock)

    assert (page.next, page.lines, page.first) == (0, [], None)


async def test_a_page_without_lines_keeps_the_newest_number(connect: Connect) -> None:
    clock = connect(_Clock(_body(newest=12)))

    page = await _logs(clock, 12)

    assert (page.next, page.lines) == (12, [])


async def test_nothing_but_the_log_is_requested(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _logs(clock)
    await _logs(clock, 3)

    assert handler.paths == [_PATH, _PATH]


async def test_unknown_keys_are_kept_and_not_shown(connect: Connect) -> None:
    clock = connect(_Clock(_body("a", level=f"{_MARK}-level")))

    page = await _logs(clock)

    assert page.model_extra == {"level": f"{_MARK}-level"}
    assert _MARK not in repr(page)


@pytest.mark.parametrize("after", [True, 1.5, "1", None, -1, 2**32, 2**64, b"1", [1]])
async def test_a_bad_after_sends_nothing(connect: Connect, after: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="after"):
        await _logs(clock, after)

    assert handler.requests == []


async def test_the_largest_after_is_sent(connect: Connect) -> None:
    handler = _Clock(_body(newest=5))
    clock = connect(handler)

    page = await _logs(clock, 2**32 - 1)

    assert handler.requests[0].url.query == b"after=4294967295"
    assert page.lines == []


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (lambda: error_answer(401, "unauthorized"), AuthenticationError),
        (lambda: error_answer(403, "forbidden"), ForbiddenError),
        (lambda: error_answer(500, "internal"), ApiError),
    ],
    ids=["401", "403", "500"],
)
async def test_an_error_answer_raises_its_error(
    connect: Connect, answer: Callable[[], httpx.Response], error: type[Exception]
) -> None:
    handler = _Clock(answer())
    clock = connect(handler)

    with pytest.raises(error):
        await _logs(clock)

    assert len(handler.requests) == 1


async def test_the_method_that_is_not_allowed_raises_an_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(405, "methodNotAllowed")))

    with pytest.raises(ApiError):
        await _logs(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _body("a"))
    clock = connect(handler)

    page = await _logs(clock)

    assert page.lines == ["a"]
    assert len(handler.requests) == 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _logs(clock)

    assert len(handler.requests) == 3


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"next": "1", "lines": ["a"]}),
        lambda: httpx.Response(200, json={"next": 1, "lines": "a"}),
        lambda: httpx.Response(200, json={"next": 1, "lines": [1]}),
        lambda: httpx.Response(200, json={"next": 1}),
        lambda: httpx.Response(200, json={"next": 1, "lines": ["a", "b"]}),
        lambda: httpx.Response(200, json={"next": -1, "lines": []}),
    ],
    ids=[
        "not JSON",
        "empty",
        "array",
        "text number",
        "text lines",
        "number line",
        "no lines",
        "too many lines",
        "negative number",
    ],
)
async def test_an_answer_that_is_not_valid_raises_invalid_response_error(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    handler = _Clock(answer())
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _logs(clock)

    assert len(handler.requests) == 1


def _refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize(
    ("outcome", "error"),
    [(_refuse_connection, ConnectionFailed), (_time_out, RequestTimeout)],
)
async def test_a_failing_connection_raises_its_error(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    clock = connect(outcome, max_retries=0)

    with pytest.raises(error):
        await _logs(clock)


async def test_the_capabilities_are_neither_asked_for_nor_dropped(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    cache: Any = clock.client._capability_cache
    keep = cache.keeper()
    capabilities = Capabilities.model_validate(LINUX_CAPABILITIES)
    keep(capabilities)

    await _logs(clock)

    assert cache.value is capabilities
    assert handler.paths == [_PATH]


async def test_the_lines_are_not_in_the_log_of_the_library(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(_body(f"12:00:00 {_MARK}")))

    with caplog.at_level(logging.DEBUG):
        page = await _logs(clock)

    assert _MARK in page.lines[0]
    assert _MARK not in caplog.text


async def test_the_page_can_be_dumped_with_its_lines(connect: Connect) -> None:
    clock = connect(_Clock(_body(f"12:00:00 {_MARK}")))

    page = await _logs(clock)

    assert json.loads(page.model_dump_json())["lines"] == [f"12:00:00 {_MARK}"]
