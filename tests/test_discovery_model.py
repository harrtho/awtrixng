"""Tests for the model of a clock that was found by the discovery."""

import dataclasses

import pytest

from awtrixng import AwtrixError, DiscoveredClock, DiscoveryError


def test_the_port_is_80_by_default() -> None:
    clock = DiscoveredClock(hostname="clock.example", address="192.0.2.10")

    assert clock.port == 80


def test_the_fields_are_kept() -> None:
    clock = DiscoveredClock(hostname="clock.example", address="192.0.2.10", port=8080)

    assert (clock.hostname, clock.address, clock.port) == (
        "clock.example",
        "192.0.2.10",
        8080,
    )


def test_the_clock_is_frozen() -> None:
    clock = DiscoveredClock(hostname="clock.example", address="192.0.2.10")

    with pytest.raises(dataclasses.FrozenInstanceError):
        clock.port = 81  # type: ignore[misc]


def test_equal_clocks_are_one_member_of_a_set() -> None:
    first = DiscoveredClock(hostname="clock.example", address="192.0.2.10")
    second = DiscoveredClock(hostname="clock.example", address="192.0.2.10", port=80)

    assert first == second
    assert len({first, second}) == 1


def test_the_repr_shows_the_values() -> None:
    clock = DiscoveredClock(hostname="clock.example", address="192.0.2.10")

    assert repr(clock) == (
        "DiscoveredClock(hostname='clock.example', address='192.0.2.10', port=80)"
    )


def test_the_error_is_a_library_error() -> None:
    assert issubclass(DiscoveryError, AwtrixError)
