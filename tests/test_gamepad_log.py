"""Tests that no name or address of a controller is logged or shown in an error."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import AwtrixError, InvalidResponseError
from tests.clients import Connect, resolve

_MARK = "MARKER-8842-vt"
_ADDRESS = "00:00:5E:00:53:01"
_CAPABILITIES = "/api/v1/capabilities"
_LOGGERS = ("awtrixng", "httpx", "httpcore")
_READY: dict[str, Any] = {
    "id": 1,
    "state": "ready",
    "name": f"{_MARK}-pad",
    "address": _ADDRESS,
    "player": 1,
}


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _clock(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "linux"}, "gamepad": True}
            )
        return answer

    return handler


async def test_the_log_of_a_read_holds_no_name_and_no_address(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={"devices": [_READY], "remotes": []}))
    )
    _levels(caplog)

    state = await resolve(clock.client.gamepad.state())

    assert state.devices[0].name == f"{_MARK}-pad"
    assert caplog.records
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, json={"devices": [{**_READY, "name": 5}]}),
        lambda: httpx.Response(200, json={"devices": f"{_MARK}-{_ADDRESS}"}),
        lambda: httpx.Response(200, text=f"<html>{_MARK} {_ADDRESS}</html>"),
    ],
    ids=["wrong-type", "wrong-devices", "html"],
)
async def test_an_answer_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[], httpx.Response],
) -> None:
    clock = connect(_clock(answer()))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.gamepad.state())

    assert _MARK not in str(caught.value)
    assert _ADDRESS not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


async def test_the_text_of_an_error_of_the_clock_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "internal", "message": f"{_MARK} {_ADDRESS}"}}
    clock = connect(_clock(httpx.Response(500, json=body)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await resolve(clock.client.gamepad.state())

    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text
