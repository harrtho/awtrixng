"""Tests that no setting of the voice assistant is logged or shown in an error."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import AwtrixError, InvalidResponseError
from tests.clients import Connect, resolve

_MARK = "MARKER-6613-wk"
_CAPABILITIES = "/api/v1/capabilities"
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _body(**changes: Any) -> dict[str, Any]:
    return {
        "config": {
            "enabled": True,
            "wakeWord": False,
            "wakeSensitivity": "normal",
            "wakeCutoff": None,
            "assistant": f"app:{_MARK}",
            "url": f"http://{_MARK}.invalid:8123",
            "pipeline": f"{_MARK}-pipeline",
            "device": f"{_MARK}device",
            "tokenSet": True,
        },
        "state": "ready",
        "error": "",
        "lastError": "",
        "wakeWordAvailable": True,
        "wakeListening": False,
        "assistantApps": [f"{_MARK}-app"],
        "pipelines": [{"id": f"{_MARK}-id"}],
        **changes,
    }


def _clock(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "linux"}, "voice": True}
            )
        return answer

    return handler


async def test_the_log_of_a_read_holds_no_setting(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_clock(httpx.Response(200, json=_body())))
    _levels(caplog)

    state = await resolve(clock.client.voice.state())

    assert state.config.url == f"http://{_MARK}.invalid:8123"
    assert caplog.records
    assert _MARK not in caplog.text


async def test_nothing_of_the_state_is_in_its_representation(
    connect: Connect,
) -> None:
    clock = connect(_clock(httpx.Response(200, json=_body())))

    state = await resolve(clock.client.voice.state())

    assert _MARK not in repr(state)
    assert _MARK not in str(state)


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, json=_body(state=5)),
        lambda: httpx.Response(200, json=_body(assistantApps=[1, _MARK])),
        lambda: httpx.Response(200, json={"config": _body()["config"]}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["wrong-type", "wrong-item", "missing", "html"],
)
async def test_an_answer_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[], httpx.Response],
) -> None:
    clock = connect(_clock(answer()))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.voice.state())

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text


async def test_the_text_of_an_error_of_the_clock_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "internal", "message": _MARK}}
    clock = connect(_clock(httpx.Response(500, json=body)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await resolve(clock.client.voice.state())

    assert _MARK not in caplog.text
