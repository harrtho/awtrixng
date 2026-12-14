"""Tests that no name of a Wi-Fi network is logged or shown by the scan."""

import logging

import httpx
import pytest

from awtrixng import ApiError, InvalidResponseError, RequestTimeout
from tests.clients import Connect, resolve

_MARK = "NETMARK-5527-zk"
_LOGGERS = ("awtrixng", "httpx", "httpcore")
_NETWORKS = [
    {"ssid": f"{_MARK}-a", "rssi": -52, "enc": True},
    {"ssid": f"{_MARK}-b", "rssi": -78, "enc": False},
]


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _assert_no_mark(caplog: pytest.LogCaptureFixture) -> None:
    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


async def test_the_log_of_a_scan_holds_no_name(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    answers = [httpx.Response(202, json={"scanning": True})]
    answers.append(httpx.Response(200, json=_NETWORKS))

    def handler(request: httpx.Request) -> httpx.Response:
        answer = answers.pop(0)
        return httpx.Response(answer.status_code, content=answer.content)

    clock = connect(handler)
    _levels(caplog)

    networks = await resolve(clock.client.system.wifi_scan())

    assert [network.ssid for network in networks] == [
        f"{_MARK}-a",
        f"{_MARK}-b",
    ]
    _assert_no_mark(caplog)


async def test_the_result_shows_no_name_in_repr_or_str(connect: Connect) -> None:
    clock = connect(lambda request: httpx.Response(200, json=_NETWORKS))

    networks = await resolve(clock.client.system.wifi_scan())

    assert _MARK not in repr(networks)
    assert _MARK not in str(networks)
    assert all(_MARK not in repr(network) for network in networks)


@pytest.mark.parametrize("status", [401, 403, 500, 503])
async def test_the_log_of_an_error_that_echoes_a_name_holds_none(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int
) -> None:
    body = {"error": {"code": "echo", "message": f"{_MARK}-a {_MARK}-b"}}
    clock = connect(lambda request: httpx.Response(status, json=body))
    _levels(caplog)

    # A busy clock is put up with, and the scan then runs out of time.
    with pytest.raises(RequestTimeout if status == 503 else ApiError):
        await resolve(clock.client.system.wifi_scan(timeout=1.0))

    _assert_no_mark(caplog)


async def test_the_log_of_an_answer_that_is_not_valid_holds_no_name(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    items = [{"ssid": f"{_MARK}-a", "rssi": "weak", "enc": True}]
    clock = connect(lambda request: httpx.Response(200, json=items))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as error:
        await resolve(clock.client.system.wifi_scan())

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
    assert _MARK not in repr(error.value)
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


async def test_the_log_of_a_bad_scanning_answer_holds_no_name(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"scanning": False, "ssid": f"{_MARK}-a"}
    clock = connect(lambda request: httpx.Response(202, json=body))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as error:
        await resolve(clock.client.system.wifi_scan())

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)


async def test_the_log_of_a_scan_that_ran_out_of_time_holds_no_name(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"scanning": True, "ssid": f"{_MARK}-a"}
    clock = connect(lambda request: httpx.Response(202, json=body))
    _levels(caplog)

    with pytest.raises(RequestTimeout, match="did not finish") as error:
        await resolve(clock.client.system.wifi_scan(timeout=2.0))

    _assert_no_mark(caplog)
    assert _MARK not in str(error.value)
