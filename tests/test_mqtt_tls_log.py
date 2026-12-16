"""Tests that no fingerprint of a broker is logged or shown in an error."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import AwtrixError, InvalidResponseError
from tests.clients import Connect, resolve

_MARK = "MARKER-8842-vt"
_FINGERPRINT = "ab" * 32
_CAPABILITIES = "/api/v1/capabilities"
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _clock(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "linux"}, "mqttTls": True}
            )
        return answer

    return handler


async def test_the_log_of_a_read_holds_no_fingerprint(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={"ca": "public", "pending": _FINGERPRINT}))
    )
    _levels(caplog)

    state = await resolve(clock.client.mqtt_tls.state())

    assert state.pending == _FINGERPRINT
    assert caplog.records
    assert _FINGERPRINT not in caplog.text


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, json={"ca": 5, "pending": _FINGERPRINT}),
        lambda: httpx.Response(200, json={"ca": f"{_MARK}-{_FINGERPRINT}"}),
        lambda: httpx.Response(200, text=f"<html>{_MARK} {_FINGERPRINT}</html>"),
    ],
    ids=["wrong-type", "missing", "html"],
)
async def test_an_answer_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[], httpx.Response],
) -> None:
    clock = connect(_clock(answer()))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.mqtt_tls.state())

    assert _MARK not in str(caught.value)
    assert _FINGERPRINT not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text
    assert _FINGERPRINT not in caplog.text


async def test_the_text_of_an_error_of_the_clock_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "internal", "message": f"{_MARK} {_FINGERPRINT}"}}
    clock = connect(_clock(httpx.Response(500, json=body)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await resolve(clock.client.mqtt_tls.state())

    assert _MARK not in caplog.text
    assert _FINGERPRINT not in caplog.text


async def test_the_log_of_a_deletion_holds_no_fingerprint(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={"ca": "public", "pending": _FINGERPRINT}))
    )
    _levels(caplog)

    state = await resolve(clock.client.mqtt_tls.delete_ca())

    assert state.pending == _FINGERPRINT
    assert caplog.records
    assert _FINGERPRINT not in caplog.text


async def test_an_answer_to_a_deletion_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, text=f"<html>{_MARK} {_FINGERPRINT}</html>"))
    )
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.mqtt_tls.delete_ca())

    assert _MARK not in str(caught.value)
    assert _FINGERPRINT not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text
    assert _FINGERPRINT not in caplog.text


async def test_the_text_of_an_error_of_a_deletion_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "internal", "message": f"{_MARK} {_FINGERPRINT}"}}
    clock = connect(_clock(httpx.Response(500, json=body)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await resolve(clock.client.mqtt_tls.delete_ca())

    assert _MARK not in caplog.text
    assert _FINGERPRINT not in caplog.text
