"""Tests that the text of an uploaded CA is neither logged nor shown in an error."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import (
    AwtrixError,
    InsufficientStorageError,
    InvalidValueError,
)
from tests.clients import Connect, resolve
from tests.pems import CA

_MARK = "MARKER-8842-vt"
_PEM = f"# {_MARK}\n" + CA
_BODY = CA.splitlines()[1]
_CAPABILITIES = "/api/v1/capabilities"
# The tests use a mock transport. The loggers of httpx and of httpcore are set to
# DEBUG as well, but httpcore sits below the transport that is replaced here, so
# it logs nothing in these tests and shows nothing about the real transport. Only
# the records of awtrixng and of httpx count as checked.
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


def _assert_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    assert caplog.records
    assert _MARK not in caplog.text
    assert _BODY not in caplog.text
    assert "BEGIN CERTIFICATE" not in caplog.text


async def test_the_log_of_an_upload_holds_no_text(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={"ca": "uploaded", "pending": None}))
    )
    _levels(caplog)

    state = await resolve(clock.client.mqtt_tls.set_ca(_PEM))

    assert state.ca == "uploaded"
    _assert_not_logged(caplog)


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (
            lambda: httpx.Response(
                422,
                json={
                    "error": {
                        "code": "validationFailed",
                        "message": "invalid certificate",
                        "field": "certificate",
                    }
                },
            ),
            InvalidValueError,
        ),
        (
            lambda: httpx.Response(
                507, json={"error": {"code": "insufficientStorage", "message": "x"}}
            ),
            InsufficientStorageError,
        ),
        (lambda: httpx.Response(500, text=f"<html>{_MARK}</html>"), AwtrixError),
    ],
    ids=["422", "507", "500"],
)
async def test_an_error_of_the_clock_shows_and_logs_no_text(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[], httpx.Response],
    error: type[AwtrixError],
) -> None:
    clock = connect(_clock(answer()))
    _levels(caplog)

    with pytest.raises(error) as caught:
        await resolve(clock.client.mqtt_tls.set_ca(_PEM))

    caplog_text = caplog.text
    assert "BEGIN CERTIFICATE" not in caplog_text
    assert _BODY not in caplog_text
    assert "BEGIN CERTIFICATE" not in str(caught.value)
    assert _BODY not in str(caught.value)
    assert _BODY not in repr(caught.value)


@pytest.mark.parametrize(
    "pem",
    [None, "", f"# {_MARK}", f"{_MARK}\ud800", f"# {_MARK}\nPRIVATE KEY", "x" * 70000],
    ids=["none", "empty", "no-block", "surrogate", "private-key", "too-long"],
)
async def test_a_refused_text_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture, pem: Any
) -> None:
    clock = connect(_clock(httpx.Response(200, json={})))
    _levels(caplog)

    with pytest.raises(ValueError, match="pem") as caught:
        await resolve(clock.client.mqtt_tls.set_ca(pem))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text
