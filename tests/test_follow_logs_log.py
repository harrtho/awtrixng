"""Tests that no line of the log is logged or shown by the library.

A line can hold the names of networks, addresses and the output of scripts, so
nothing but the lines that are given out may hold one.
"""

import logging
from typing import Any

import httpx
import pytest

from awtrixng import ApiError, InvalidResponseError, RequestTimeout
from tests.clients import Connect, error_answer, resolve
from tests.test_follow_logs import (
    _close,
    _Device,
    _next,
    _start,
    _take,
    fail,
    nothing,
    refuse,
    restart,
)

_MARK = "LOGMARK-6618-dn"
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _assert_no_mark(caplog: pytest.LogCaptureFixture) -> None:
    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


def _marked(device: _Device, count: int, boot: int = 0) -> None:
    for number in range(count):
        device.log.append(f"12:00:0{number} {_MARK} boot {boot} line {number}")


async def test_the_log_of_following_holds_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    device = _Device(nothing, nothing)
    _marked(device, 3)
    clock = _start(connect, device)
    _levels(caplog)
    lines = clock.client.device.follow_logs()

    seen = await _take(lines, 3)

    assert all(_MARK in line for line in seen)
    await _close(lines)
    _assert_no_mark(caplog)


async def test_the_log_of_a_restart_and_an_outage_holds_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    def boot(device: _Device) -> None:
        device.log.restart()
        _marked(device, 2, boot=1)

    device = _Device(nothing, refuse(), fail(lambda: error_answer(503, "busy")), boot)
    _marked(device, 3)
    clock = _start(connect, device)
    _levels(caplog)
    lines = clock.client.device.follow_logs()

    assert len(await _take(lines, 5)) == 5

    await _close(lines)
    _assert_no_mark(caplog)
    assert any("ConnectionFailed" in record.getMessage() for record in caplog.records)


async def test_the_log_of_a_restart_to_higher_numbers_holds_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    device = _Device(nothing, restart(0))
    _marked(device, 3)

    def boot(device: _Device) -> None:
        device.log.restart()
        _marked(device, 12, boot=1)

    device.script[1] = boot
    clock = _start(connect, device)
    _levels(caplog)
    lines = clock.client.device.follow_logs()

    assert len(await _take(lines, 15)) == 15

    await _close(lines)
    _assert_no_mark(caplog)


async def test_the_page_shows_no_line_in_repr_or_str(connect: Connect) -> None:
    device = _Device()
    _marked(device, 3)
    clock = _start(connect, device)

    logs: Any = clock.client.device.logs
    page = await resolve(logs())

    assert _MARK in page.lines[0]
    for shown in (repr(page), str(page), repr([page]), f"{page}", f"{page!r}"):
        assert _MARK not in shown
        assert "next=3" in shown


async def test_the_iterator_shows_no_line(connect: Connect) -> None:
    device = _Device()
    _marked(device, 3)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert _MARK in await _next(lines)

    assert _MARK not in repr(lines)
    assert _MARK not in str(lines)
    await _close(lines)
    assert _MARK not in repr(lines)


async def test_the_error_of_an_answer_that_is_not_valid_shows_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"next": "3", "lines": [f"12:00:00 {_MARK}"], "extra": _MARK}
    clock = connect(lambda request: httpx.Response(200, json=body))
    _levels(caplog)
    lines = clock.client.device.follow_logs()

    with pytest.raises(InvalidResponseError) as error:
        await _next(lines)

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
    assert _MARK not in repr(error.value)
    assert error.value.__cause__ is None
    assert error.value.__context__ is None
    await _close(lines)


async def test_the_error_of_a_page_with_too_many_lines_shows_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"next": 1, "lines": [f"{_MARK} a", f"{_MARK} b"]}
    clock = connect(lambda request: httpx.Response(200, json=body))
    _levels(caplog)

    logs: Any = clock.client.device.logs
    with pytest.raises(InvalidResponseError) as error:
        await resolve(logs())

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
    assert _MARK not in repr(error.value)
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


async def test_the_timeout_of_an_outage_shows_no_line(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    device = _Device(nothing, *[refuse() for _ in range(20)])
    _marked(device, 2)
    clock = _start(connect, device)
    _levels(caplog)
    lines = clock.client.device.follow_logs(reconnect_timeout=3.0)
    await _take(lines, 2)

    with pytest.raises(RequestTimeout) as error:
        await _next(lines)

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
    assert _MARK not in repr(error.value)
    await _close(lines)


async def test_a_busy_clock_that_echoes_a_line_does_not_get_it_into_the_log(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "serviceBusy", "message": f"{_MARK} echo"}}
    clock = connect(lambda request: httpx.Response(503, json=body))
    _levels(caplog)
    lines = clock.client.device.follow_logs(reconnect_timeout=2.0)

    with pytest.raises(RequestTimeout) as error:
        await _next(lines)

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
    assert _MARK not in repr(error.value)
    await _close(lines)


async def test_an_error_answer_that_echoes_a_line_does_not_get_it_into_the_log(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "echo", "message": f"{_MARK} echo"}}
    clock = connect(lambda request: httpx.Response(500, json=body))
    _levels(caplog)
    logs: Any = clock.client.device.logs

    with pytest.raises(ApiError):
        await resolve(logs())

    _assert_no_mark(caplog)
