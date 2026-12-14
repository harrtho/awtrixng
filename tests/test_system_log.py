"""Tests that nothing about the configuration of the system is logged."""

import logging

import httpx
import pytest

from awtrixng import AwtrixError, InvalidResponseError
from tests.answers import SYSTEM_LINUX
from tests.clients import Connect, Driver, resolve

_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _echo(status: int) -> httpx.Response:
    """Return an error answer that repeats the secrets, as a server could."""
    body = {"error": {"code": "echo", "message": " ".join(_SECRETS.values())}}
    return httpx.Response(status, json=body)


async def _get(clock: Driver, *, include_secrets: bool) -> object:
    return await resolve(clock.client.system.get(include_secrets=include_secrets))


@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_a_read_holds_no_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture, include_secrets: bool
) -> None:
    clock = connect(
        lambda request: httpx.Response(200, json={**SYSTEM_LINUX, **_SECRETS})
    )
    _levels(caplog)

    await _get(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


@pytest.mark.parametrize("status", [401, 403, 500])
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_an_error_that_echoes_the_secrets_holds_none(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    status: int,
    include_secrets: bool,
) -> None:
    clock = connect(lambda request: _echo(status))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await _get(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text


async def test_the_log_of_an_answer_that_cannot_be_read_holds_no_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        lambda request: httpx.Response(200, json={"mqttPort": "x", **_SECRETS})
    )
    _levels(caplog)

    with pytest.raises(InvalidResponseError):
        await _get(clock, include_secrets=True)

    assert _MARK not in caplog.text
