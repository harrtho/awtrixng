"""Tests for the display methods of both clients."""

import base64
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import DisplayState, InvalidResponseError
from tests.answers import DISPLAY_STATE, PLAIN_DISPLAY_STATE
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


# A method of either client, called with the driver.
_Call = Callable[[Driver], Awaitable[None]]


async def _on(clock: Driver) -> None:
    await resolve(clock.client.display.on())


async def _off(clock: Driver) -> None:
    await resolve(clock.client.display.off())


# Each method that switches the display, with the body that it sends.
_switch_calls = pytest.mark.parametrize(
    ("call", "body"),
    [
        pytest.param(_on, b'{"power":true}', id="on"),
        pytest.param(_off, b'{"power":false}', id="off"),
    ],
)


@pytest.mark.parametrize("name", ["DisplayResource", "AsyncDisplayResource"])
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize("answer", [DISPLAY_STATE, PLAIN_DISPLAY_STATE])
async def test_state_is_read(connect: Connect, answer: dict[str, Any]) -> None:
    handler = _Clock(httpx.Response(200, json=answer))
    clock = connect(handler, **_LOGIN)

    state = await resolve(clock.client.display.state())

    assert state == DisplayState.model_validate(answer)
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"{}",
        b'{"ok":true}',
        b'{"power":true,"overlaySettings":[]}',
        b'{"power":true,"moodlight":5}',
        b'{"power":true,"overlaySettings":{"palette":5}}',
    ],
)
async def test_invalid_answer_to_reading_raises(
    connect: Connect, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.display.state())

    assert len(handler.requests) == 1


@_switch_calls
async def test_display_is_switched(connect: Connect, call: _Call, body: bytes) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await call(clock)

    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.url.query == b""
    assert request.read() == body
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_switching_returns_nothing(connect: Connect) -> None:
    clock = connect()

    # mypy objects to using the results, which are checked here.
    on = await resolve(clock.client.display.on())  # type: ignore[func-returns-value]
    off = await resolve(
        clock.client.display.off()  # type: ignore[func-returns-value]
    )

    assert (on, off) == (None, None)


@_switch_calls
@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_invalid_answer_to_switching_raises(
    connect: Connect, call: _Call, body: bytes, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await call(clock)

    assert [request.read() for request in handler.requests] == [body]


@_switch_calls
async def test_switching_is_retried_while_the_clock_is_busy(
    connect: Connect, call: _Call, body: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await call(clock)

    sent = [
        (request.method, request.headers["Content-Type"], request.read())
        for request in handler.requests
    ]
    assert sent == [("PATCH", "application/json", body)] * 2
    assert len(clock.sleeps) == 1
