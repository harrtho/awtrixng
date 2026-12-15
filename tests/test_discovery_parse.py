"""Tests for the checks and the parser of the UDP discovery."""

import math

import pytest

from awtrixng.discovery import (
    MAX_REPLY_BYTES,
    MAX_RESULTS,
    _check_arguments,
    _parse_reply,
    _Replies,
)
from awtrixng.models.discovery import DiscoveredClock

_GOOD = {
    "timeout": 2.0,
    "broadcast": "255.255.255.255",
    "request_port": 4210,
    "reply_port": 4211,
}


def _check(**changes: object) -> None:
    _check_arguments(**{**_GOOD, **changes})


def test_the_default_arguments_are_valid() -> None:
    _check()


@pytest.mark.parametrize("timeout", [1, 0.1, 60, 60.0])
def test_valid_timeouts_pass(timeout: float) -> None:
    _check(timeout=timeout)


@pytest.mark.parametrize(
    "timeout",
    [
        0,
        0.0,
        -1,
        math.nan,
        math.inf,
        -math.inf,
        True,
        False,
        "2",
        None,
        60.1,
        1e9,
        10**400,
        -(10**400),
    ],
)
def test_invalid_timeouts_are_refused(timeout: object) -> None:
    with pytest.raises(ValueError) as error:
        _check(timeout=timeout)

    assert str(error.value) == (
        "timeout must be a number of seconds above 0 and at most 60"
    )


@pytest.mark.parametrize("broadcast", ["127.0.0.1", "192.0.2.255", "0.0.0.0"])
def test_valid_broadcast_addresses_pass(broadcast: str) -> None:
    _check(broadcast=broadcast)


@pytest.mark.parametrize(
    "broadcast",
    [
        "",
        "clock.example",
        "::1",
        "192.0.2",
        "192.0.2.256",
        " 127.0.0.1",
        "127.0.0.01",
        2130706433,
        None,
        b"127.0.0.1",
    ],
)
def test_invalid_broadcast_addresses_are_refused(broadcast: object) -> None:
    with pytest.raises(ValueError) as error:
        _check(broadcast=broadcast)

    assert str(error.value) == "broadcast must be an IPv4 address as text"
    assert error.value.__cause__ is None


@pytest.mark.parametrize("name", ["request_port", "reply_port"])
@pytest.mark.parametrize("port", [0, -1, 65536, True, 4210.0, "4210", None])
def test_invalid_ports_are_refused(name: str, port: object) -> None:
    with pytest.raises(ValueError, match=f"{name} must be an integer from 1 to 65535"):
        _check(**{name: port})


@pytest.mark.parametrize("port", [1, 65535])
def test_the_edges_of_the_ports_pass(port: int) -> None:
    _check(request_port=port, reply_port=2)


def test_equal_ports_are_refused() -> None:
    with pytest.raises(ValueError, match="differ"):
        _check(request_port=5000, reply_port=5000)


def test_a_plain_hostname_has_the_port_80() -> None:
    assert _parse_reply(b"clock-1") == ("clock-1", 80)


def test_a_hostname_with_a_port() -> None:
    assert _parse_reply(b"clock-1:8080") == ("clock-1", 8080)


@pytest.mark.parametrize("port", [1, 65535])
def test_the_edges_of_the_web_port(port: int) -> None:
    assert _parse_reply(f"c:{port}".encode()) == ("c", port)


def test_surrounding_white_space_is_removed() -> None:
    assert _parse_reply(b" clock-1:81\r\n") == ("clock-1", 81)


def test_a_hostname_may_hold_non_ascii_letters() -> None:
    assert _parse_reply("küche:90".encode()) == ("küche", 90)


def test_the_longest_answer_is_read() -> None:
    assert _parse_reply(b"a" * MAX_REPLY_BYTES) == ("a" * MAX_REPLY_BYTES, 80)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"   ",
        b":",
        b":80",
        b"host:",
        b"host:abc",
        b"host:0",
        b"host:65536",
        b"host:+80",
        b"host:-80",
        b"host: 80",
        b"host:8 0",
        b"host:80:81",
        b"host:\xd9\xa8",
        b"ho\x00st",
        b"ho\tst",
        b"ho\nst",
        b"ho\x1bst",
        "ho\u202est".encode(),
        "ho\u200bst".encode(),
        "ho\u2028st".encode(),
        "ho\u2029st".encode(),
        "ho\u00a0st".encode(),
        "ho\ue000st".encode(),
        b"\xff\xfe",
        b"host\xc3",
        b"a" * (MAX_REPLY_BYTES + 1),
    ],
)
def test_malformed_answers_are_ignored(data: bytes) -> None:
    assert _parse_reply(data) is None


def test_a_clock_is_taken_with_its_address() -> None:
    replies = _Replies()

    replies.add(b"clock-1:81", "192.0.2.5")

    assert replies.result() == [DiscoveredClock("clock-1", "192.0.2.5", 81)]


def test_malformed_answers_are_not_taken() -> None:
    replies = _Replies()

    replies.add(b"host:0", "192.0.2.5")

    assert replies.result() == []


def test_the_same_address_and_port_is_taken_once_and_the_first_wins() -> None:
    replies = _Replies()

    replies.add(b"first", "192.0.2.5")
    replies.add(b"second", "192.0.2.5")

    assert replies.result() == [DiscoveredClock("first", "192.0.2.5", 80)]


def test_another_port_or_address_is_another_clock() -> None:
    replies = _Replies()

    replies.add(b"a", "192.0.2.5")
    replies.add(b"a:81", "192.0.2.5")
    replies.add(b"a", "192.0.2.6")

    assert len(replies.result()) == 3


def test_the_result_is_sorted_by_address_number_and_port() -> None:
    replies = _Replies()

    replies.add(b"c", "192.0.2.10")
    replies.add(b"b:90", "192.0.2.9")
    replies.add(b"a:81", "192.0.2.9")

    assert [(clock.address, clock.port) for clock in replies.result()] == [
        ("192.0.2.9", 81),
        ("192.0.2.9", 90),
        ("192.0.2.10", 80),
    ]


def test_a_flood_of_clocks_is_cut_at_the_limit() -> None:
    replies = _Replies()

    for number in range(MAX_RESULTS + 50):
        replies.add(b"c", f"10.0.{number // 256}.{number % 256}")

    result = replies.result()
    assert len(result) == MAX_RESULTS
    assert result[0].address == "10.0.0.0"


def test_a_known_clock_is_still_not_doubled_at_the_limit() -> None:
    replies = _Replies()
    for number in range(MAX_RESULTS):
        replies.add(b"c", f"10.0.{number // 256}.{number % 256}")

    replies.add(b"other", "10.0.0.0")

    assert len(replies.result()) == MAX_RESULTS
    assert replies.result()[0].hostname == "c"
