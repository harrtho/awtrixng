"""Tests for the asynchronous UDP discovery, on the loopback network only."""

import asyncio
import inspect
import logging
import socket
import time
from typing import Any

import pytest

from awtrixng import DiscoveryError
from awtrixng.discovery import (
    MAX_RESULTS,
    DiscoveredClock,
    discover,
    discover_async,
)
from tests.discovery_fake import (
    LOOPBACK,
    fake_clock,
    free_udp_port,
    free_udp_ports,
    record_sockets,
)

_BAD_TIMEOUT = "timeout must be a number of seconds above 0 and at most 60"


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[socket.socket]:
    """Record the sockets that are made while the test runs."""
    return record_sockets(monkeypatch)


async def _discover(
    port: int, reply_port: int, timeout: float = 0.4
) -> list[DiscoveredClock]:
    return await discover_async(
        timeout, LOOPBACK, request_port=port, reply_port=reply_port
    )


async def _found(replies: list[bytes], timeout: float = 0.4) -> list[DiscoveredClock]:
    reply_port = free_udp_port()
    with fake_clock(replies, reply_port) as clock:
        return await _discover(clock.port, reply_port, timeout)


async def test_a_clock_without_a_port_has_the_port_80() -> None:
    assert await _found([b"clock-1"]) == [DiscoveredClock("clock-1", LOOPBACK, 80)]


async def test_a_clock_with_a_port() -> None:
    assert await _found([b"clock-1:8080"]) == [
        DiscoveredClock("clock-1", LOOPBACK, 8080)
    ]


async def test_nothing_is_found_without_an_answer() -> None:
    assert await _found([]) == []


async def test_the_request_is_sent_once_to_the_request_port() -> None:
    reply_port = free_udp_port()
    with fake_clock([b"clock-1"], reply_port) as clock:
        await _discover(clock.port, reply_port)

    assert clock.requests == [b"FIND_AWTRIXNG"]


async def test_malformed_answers_are_ignored_and_a_good_one_is_kept() -> None:
    bad = [b"", b":", b"host:", b"host:abc", b"host:0", b"a:1:2", b"\xff", b"x" * 200]

    assert await _found([*bad, b"good:81"]) == [DiscoveredClock("good", LOOPBACK, 81)]


async def test_a_datagram_longer_than_an_answer_between_two_answers_is_ignored() -> (
    None
):
    assert await _found([b"first", b"x" * 4096, b"second:81"]) == [
        DiscoveredClock("first", LOOPBACK, 80),
        DiscoveredClock("second", LOOPBACK, 81),
    ]


async def test_doubles_are_dropped_and_the_result_is_sorted() -> None:
    found = await _found([b"c:90", b"a:81", b"first", b"second", b"first"])

    assert found == [
        DiscoveredClock("first", LOOPBACK, 80),
        DiscoveredClock("a", LOOPBACK, 81),
        DiscoveredClock("c", LOOPBACK, 90),
    ]


async def test_a_flood_of_clocks_is_cut_at_the_limit() -> None:
    replies = [f"c:{port}".encode() for port in range(1, MAX_RESULTS + 150)]

    assert len(await _found(replies, timeout=1.0)) == MAX_RESULTS


async def test_another_address_is_another_clock() -> None:
    reply_port = free_udp_port()
    extras = [("127.0.0.2", b"other")]
    with fake_clock([b"clock-1"], reply_port, extras) as clock:
        found = await _discover(clock.port, reply_port)
    if not all(clock.extras_sent):
        pytest.skip("the system has no 127.0.0.2")

    assert [found_clock.address for found_clock in found] == ["127.0.0.1", "127.0.0.2"]


async def test_the_whole_timeout_is_waited_when_a_clock_answered() -> None:
    started = time.monotonic()
    await _found([b"clock-1"], timeout=0.5)

    assert time.monotonic() - started >= 0.45


async def test_the_loop_runs_while_the_discovery_waits() -> None:
    ticks: list[int] = []

    async def tick() -> None:
        while True:
            ticks.append(1)
            await asyncio.sleep(0.02)

    ticker = asyncio.create_task(tick())
    await _found([], timeout=0.3)
    ticker.cancel()

    assert len(ticks) >= 5


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"timeout": 0}, _BAD_TIMEOUT),
        ({"timeout": float("nan")}, _BAD_TIMEOUT),
        ({"timeout": True}, _BAD_TIMEOUT),
        ({"timeout": 61}, _BAD_TIMEOUT),
        ({"broadcast": ""}, "broadcast must be an IPv4 address as text"),
        ({"broadcast": "::1"}, "broadcast must be an IPv4 address as text"),
        ({"request_port": 0}, "request_port must be an integer from 1 to 65535"),
        ({"reply_port": 65536}, "reply_port must be an integer from 1 to 65535"),
        (
            {"request_port": 5000, "reply_port": 5000},
            "request_port and reply_port must differ",
        ),
    ],
)
async def test_a_wrong_argument_opens_no_socket_and_sends_nothing(
    sockets: list[socket.socket], arguments: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError) as error:
        await discover_async(**arguments)

    assert str(error.value) == message
    assert sockets == []


async def test_a_taken_reply_port_raises_before_the_request_is_sent(
    sockets: list[socket.socket],
) -> None:
    reply_port = free_udp_port()
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as taken,
        fake_clock([b"clock-1"], reply_port) as clock,
    ):
        taken.bind(("", reply_port))
        with pytest.raises(DiscoveryError) as error:
            await _discover(clock.port, reply_port)

    assert str(error.value) == (
        f"the discovery cannot listen on UDP port {reply_port} (OSError)"
    )
    assert isinstance(error.value.__cause__, OSError)
    assert clock.requests == []
    assert all(made.fileno() == -1 for made in sockets)


async def test_a_failing_send_raises_and_closes_the_socket(
    monkeypatch: pytest.MonkeyPatch, sockets: list[socket.socket]
) -> None:
    def sendto(self: socket.socket, *arguments: object) -> int:
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    request_port, reply_port = free_udp_ports(2)

    with pytest.raises(DiscoveryError) as error:
        await discover_async(
            0.2, LOOPBACK, request_port=request_port, reply_port=reply_port
        )

    assert str(error.value) == (
        f"the discovery cannot send its request to UDP port {request_port} (OSError)"
    )
    assert isinstance(error.value.__cause__, OSError)
    assert sockets
    assert all(made.fileno() == -1 for made in sockets)


async def test_the_socket_is_closed_after_a_call(
    sockets: list[socket.socket],
) -> None:
    await _found([b"clock-1"])
    await asyncio.sleep(0)

    assert sockets
    assert all(made.fileno() == -1 for made in sockets)


async def test_a_cancelled_call_closes_the_endpoint_and_frees_the_port(
    sockets: list[socket.socket],
) -> None:
    request_port, reply_port = free_udp_ports(2)
    task = asyncio.create_task(
        discover_async(30, LOOPBACK, request_port=request_port, reply_port=reply_port)
    )
    await asyncio.sleep(0.2)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.sleep(0)
    assert task.cancelled()
    assert all(made.fileno() == -1 for made in sockets)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("", reply_port))


async def test_two_calls_in_a_row_both_work() -> None:
    first = await _found([b"clock-1"])
    second = await _found([b"clock-1"])

    assert first == second == [DiscoveredClock("clock-1", LOOPBACK, 80)]


async def test_a_second_call_at_the_same_time_raises() -> None:
    request_port, reply_port = free_udp_ports(2)
    running = asyncio.create_task(
        discover_async(0.6, LOOPBACK, request_port=request_port, reply_port=reply_port)
    )
    await asyncio.sleep(0.2)

    with pytest.raises(DiscoveryError):
        await discover_async(
            0.2, LOOPBACK, request_port=request_port, reply_port=reply_port
        )

    assert await running == []


async def test_nothing_of_an_answer_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    marker = "marker-host-7c1"
    caplog.set_level(logging.DEBUG)

    found = await _found([marker.encode()])

    assert found[0].hostname == marker
    assert marker not in caplog.text
    assert LOOPBACK not in caplog.text
    assert [record.name for record in caplog.records if "discover" in record.name] == []


def test_both_forms_have_the_same_signature() -> None:
    sync = inspect.signature(discover)
    asynchronous = inspect.signature(discover_async)

    assert list(sync.parameters.values()) == list(asynchronous.parameters.values())
    assert sync.return_annotation == asynchronous.return_annotation


def test_the_docstring_of_the_async_form_refers_to_the_sync_form() -> None:
    assert inspect.iscoroutinefunction(discover_async)
    assert not inspect.iscoroutinefunction(discover)
    assert "``discover``" in (discover_async.__doc__ or "")
    assert "Nothing here was seen on a hardware clock" in (discover.__doc__ or "")
    assert "Nothing here was seen on a hardware clock" in (discover_async.__doc__ or "")
