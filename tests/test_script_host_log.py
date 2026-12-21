"""Tests that no key of the script host is logged or shown in an error."""

import logging
from typing import Any

import httpx
import pytest

from awtrixng import AwtrixError, InvalidResponseError
from tests.answers import LINUX_CAPABILITIES
from tests.clients import Connect, Driver, resolve

_MARK = "MARKER-5519-zk"
_KEY = f"{_MARK}-key"
_CAPABILITIES = "/api/v1/capabilities"
_PAIRED: dict[str, Any] = {
    "mode": "remote",
    "host": "host.invalid:9",
    "link": "notFound",
    "offers": [],
}
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _clock(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        return answer

    return handler


def _echo(status: int) -> httpx.Response:
    """Return an error answer that repeats a marker, as a server could."""
    body = {"error": {"code": "forbiddenOrigin", "message": _KEY}}
    return httpx.Response(status, json=body)


async def _status(clock: Driver, *, include_secrets: bool) -> object:
    return await resolve(
        clock.client.script_host.status(include_secrets=include_secrets)
    )


@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_a_read_holds_no_key(
    connect: Connect, caplog: pytest.LogCaptureFixture, include_secrets: bool
) -> None:
    clock = connect(_clock(httpx.Response(200, json={**_PAIRED, "key": _KEY})))
    _levels(caplog)

    await _status(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_records_of_the_library_never_hold_the_query(
    connect: Connect, caplog: pytest.LogCaptureFixture, include_secrets: bool
) -> None:
    clock = connect(_clock(httpx.Response(200, json={**_PAIRED, "key": _KEY})))
    _levels(caplog)

    await _status(clock, include_secrets=include_secrets)

    ours = [r for r in caplog.records if r.name.startswith("awtrixng")]
    assert ours
    assert not any("secrets=1" in r.getMessage() for r in ours)
    assert not any("secrets=1" in str(r.args) for r in ours)


@pytest.mark.parametrize("status", [401, 403, 500])
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_an_error_that_echoes_the_marker_holds_none(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    status: int,
    include_secrets: bool,
) -> None:
    # Only the log is checked. The text of an error of the clock is the text
    # that the clock sent, and the library puts it into the message of the
    # exception as it is, so the marker is in the exception on purpose.
    clock = connect(_clock(_echo(status)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await _status(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text


async def test_the_forbidden_origin_answer_shows_the_text_of_the_clock_only(
    connect: Connect,
) -> None:
    body = {
        "error": {
            "code": "forbiddenOrigin",
            "message": "only from this device's web page",
        }
    }
    clock = connect(_clock(httpx.Response(403, json=body)))

    with pytest.raises(AwtrixError) as caught:
        await _status(clock, include_secrets=True)

    assert "only from this device's web page" in str(caught.value)
    assert "secrets" not in str(caught.value)
    assert "secrets" not in repr(caught.value)


async def test_the_log_of_an_answer_that_cannot_be_read_holds_no_key(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={**_PAIRED, "mode": 5, "key": _KEY}))
    )
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await _status(clock, include_secrets=True)

    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


async def test_the_error_of_a_refused_argument_holds_no_text(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_clock(httpx.Response(200, json=_PAIRED)))
    _levels(caplog)

    with pytest.raises(ValueError, match="include_secrets") as caught:
        await _status(clock, include_secrets=_KEY)  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)
    assert _MARK not in caplog.text


async def _act(clock: Driver, key: str) -> object:
    return await resolve(clock.client.script_host.act(key, "next"))


async def test_the_log_of_an_act_holds_no_pairing_key(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_clock(httpx.Response(200, json={"ok": True})))
    _levels(caplog)

    await _act(clock, _KEY)

    ours = [r for r in caplog.records if r.name.startswith("awtrixng")]
    assert ours
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)
    assert not any("Bearer" in record.getMessage() for record in caplog.records)


@pytest.mark.parametrize("status", [400, 401, 404, 405, 422, 503])
async def test_the_log_of_a_failed_act_holds_no_pairing_key(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int
) -> None:
    body = {"error": {"code": "unauthorized", "message": "refused"}}
    clock = connect(_clock(httpx.Response(status, json=body)), max_retries=0)
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await _act(clock, _KEY)

    assert caplog.records
    assert _MARK not in caplog.text
    assert "Bearer" not in caplog.text
