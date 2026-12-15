"""Tests for the blocking mDNS discovery, with a fake in place of zeroconf."""

import inspect
import sys
import threading
import time
from collections.abc import Callable

import pytest

from awtrixng import DiscoveredClock, DiscoveryError
from awtrixng.discovery import (
    MDNS_EXTRA_HINT,
    MDNS_SERVICE,
    discover_mdns,
    discover_mdns_async,
)
from tests.mdns_fake import FakeMdns, FakeService

TIMEOUT = 0.3
Install = Callable[..., FakeMdns]


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch) -> Install:
    def make(*services: FakeService) -> FakeMdns:
        mdns = FakeMdns(list(services))
        monkeypatch.setattr("awtrixng.discovery._load_zeroconf", mdns.api)
        return mdns

    return make


def clock_service() -> FakeService:
    return FakeService(
        f"clock.{MDNS_SERVICE}",
        port=8080,
        properties={b"id": b"0123456789ab", b"name": b"clock.example"},
    )


def test_a_service_gives_a_clock(install: Install) -> None:
    mdns = install(clock_service())

    found = discover_mdns(TIMEOUT)

    assert found == [
        DiscoveredClock("clock.example", "192.0.2.10", 8080, "0123456789ab")
    ]
    assert (mdns.created, mdns.closed, mdns.browsers_cancelled) == (1, 1, 1)


def test_the_whole_timeout_is_waited(install: Install) -> None:
    install(clock_service())
    start = time.monotonic()

    discover_mdns(TIMEOUT)

    assert time.monotonic() - start >= TIMEOUT - 0.02


def test_two_calls_in_a_row_work(install: Install) -> None:
    mdns = install(clock_service())

    assert discover_mdns(0.1) == discover_mdns(0.1)
    assert (mdns.created, mdns.closed) == (2, 2)


def test_it_works_in_a_thread_without_a_loop(install: Install) -> None:
    install(clock_service())
    result: list[list[DiscoveredClock]] = []

    thread = threading.Thread(target=lambda: result.append(discover_mdns(0.1)))
    thread.start()
    thread.join(timeout=10)

    assert len(result) == 1
    assert len(result[0]) == 1


async def test_inside_a_running_loop_it_raises_a_discovery_error(
    install: Install,
) -> None:
    mdns = install(clock_service())

    with pytest.raises(DiscoveryError, match="discover_mdns_async"):
        discover_mdns(TIMEOUT)

    assert mdns.created == 0


@pytest.mark.parametrize(
    "timeout", [0, -1, float("nan"), float("inf"), True, "2", None, 61, 10**400]
)
def test_a_wrong_timeout_is_refused_before_anything_is_created(
    install: Install, timeout: object
) -> None:
    mdns = install(clock_service())

    with pytest.raises(ValueError, match="timeout"):
        discover_mdns(timeout)  # type: ignore[arg-type]

    assert mdns.created == 0


async def test_a_wrong_timeout_in_a_running_loop_is_a_value_error(
    install: Install,
) -> None:
    install(clock_service())

    with pytest.raises(ValueError, match="timeout"):
        discover_mdns(0)


def test_a_missing_zeroconf_is_an_import_error_with_the_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "zeroconf", None)
    monkeypatch.setitem(sys.modules, "zeroconf.asyncio", None)

    with pytest.raises(ImportError) as raised:
        discover_mdns(TIMEOUT)

    assert str(raised.value) == MDNS_EXTRA_HINT


def test_both_forms_have_the_same_signature() -> None:
    sync = inspect.signature(discover_mdns)
    asynchronous = inspect.signature(discover_mdns_async)

    assert list(sync.parameters.values()) == list(asynchronous.parameters.values())
    assert sync.return_annotation == asynchronous.return_annotation


def test_the_docstring_of_the_sync_form_refers_to_the_async_form() -> None:
    assert inspect.iscoroutinefunction(discover_mdns_async)
    assert not inspect.iscoroutinefunction(discover_mdns)
    assert "``discover_mdns_async``" in (discover_mdns.__doc__ or "")
    assert "Nothing here was seen on a hardware clock" in (discover_mdns.__doc__ or "")
    assert "Nothing here was seen on a hardware clock" in (
        discover_mdns_async.__doc__ or ""
    )
