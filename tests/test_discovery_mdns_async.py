"""Tests for the mDNS discovery, with a fake in place of zeroconf.

Nothing here touches the network: the lazy import of zeroconf is replaced, and
the guard of the suite refuses the real classes.
"""

import asyncio
import logging
import subprocess
import sys
from collections.abc import Callable
from typing import Any

import pytest

from awtrixng import DiscoveredClock, DiscoveryError
from awtrixng.discovery import (
    _MAX_RESOLUTIONS,
    MAX_RESULTS,
    MDNS_EXTRA_HINT,
    MDNS_SERVICE,
    _load_zeroconf,
    discover,
    discover_mdns_async,
)
from tests.discovery_fake import free_udp_ports
from tests.mdns_fake import FakeMdns, FakeService, ServiceStateChange

TIMEOUT = 0.3
Install = Callable[..., FakeMdns]


def service(name: str = "clock", **fields: object) -> FakeService:
    fields.setdefault("properties", {b"id": b"0123456789ab", b"name": b"clock.example"})
    return FakeService(f"{name}.{MDNS_SERVICE}", **fields)  # type: ignore[arg-type]


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch) -> Install:
    def make(*services: FakeService, **options: Any) -> FakeMdns:
        mdns = FakeMdns(list(services), **options)
        monkeypatch.setattr("awtrixng.discovery._load_zeroconf", mdns.api)
        return mdns

    return make


async def test_a_service_gives_a_clock(install: Install) -> None:
    mdns = install(service(port=8080))

    found = await discover_mdns_async(TIMEOUT)

    assert found == [
        DiscoveredClock("clock.example", "192.0.2.10", 8080, "0123456789ab")
    ]
    assert mdns.browsed == [MDNS_SERVICE]


async def test_zeroconf_is_started_for_ipv4_only_and_closed(install: Install) -> None:
    mdns = install(service())

    await discover_mdns_async(TIMEOUT)

    assert [keywords["ip_version"].name for keywords in mdns.start_keywords] == [
        "V4Only"
    ]
    assert (mdns.created, mdns.closed, mdns.browsers_cancelled) == (1, 1, 1)


async def test_nothing_found_is_an_empty_list(install: Install) -> None:
    install()

    assert await discover_mdns_async(TIMEOUT) == []


async def test_the_whole_timeout_is_waited_even_if_a_service_is_found_at_once(
    install: Install,
) -> None:
    install(service())
    loop = asyncio.get_running_loop()
    start = loop.time()

    await discover_mdns_async(TIMEOUT)

    assert loop.time() - start >= TIMEOUT - 0.02


async def test_a_service_in_the_cache_is_not_requested(install: Install) -> None:
    mdns = install(service(cached=True))

    assert len(await discover_mdns_async(TIMEOUT)) == 1
    assert mdns.requests == []


async def test_a_service_that_is_not_cached_is_requested_in_milliseconds(
    install: Install,
) -> None:
    mdns = install(service(at=0.1))

    await discover_mdns_async(TIMEOUT)

    ((name, milliseconds),) = mdns.requests
    assert name == f"clock.{MDNS_SERVICE}"
    assert 0 < milliseconds <= (TIMEOUT - 0.1) * 1000


async def test_a_service_without_a_text_record_uses_its_instance_name(
    install: Install,
) -> None:
    install(service("plain", properties={}))

    assert await discover_mdns_async(TIMEOUT) == [
        DiscoveredClock("plain", "192.0.2.10", 80)
    ]


async def test_none_values_in_the_text_record_are_ignored(install: Install) -> None:
    install(service("plain", properties={b"id": None, b"name": None}))

    assert await discover_mdns_async(TIMEOUT) == [
        DiscoveredClock("plain", "192.0.2.10", 80)
    ]


async def test_only_ipv4_addresses_are_used(install: Install) -> None:
    install(
        service("six", addresses=["2001:db8::1"]),
        service("mixed", addresses=["2001:db8::2", "192.0.2.20"]),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.20"]


async def test_unspecified_multicast_and_loopback_addresses_are_dropped(
    install: Install,
) -> None:
    install(
        service("bad", addresses=["0.0.0.0", "224.0.0.251", "127.0.0.1"]),
    )

    assert await discover_mdns_async(TIMEOUT) == []


async def test_a_port_out_of_range_drops_the_service(install: Install) -> None:
    install(service("zero", port=0), service("none", port=None))

    assert await discover_mdns_async(TIMEOUT) == []


async def test_several_addresses_give_several_clocks(install: Install) -> None:
    install(service(addresses=["192.0.2.12", "192.0.2.11"]))

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.11", "192.0.2.12"]


async def test_the_result_is_sorted_by_the_numbers_of_the_address(
    install: Install,
) -> None:
    install(
        service("a", addresses=["192.0.2.100"]),
        service("b", addresses=["192.0.2.9"]),
        service("c", addresses=["192.0.2.9"], port=81),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert [(clock.address, clock.port) for clock in found] == [
        ("192.0.2.9", 80),
        ("192.0.2.9", 81),
        ("192.0.2.100", 80),
    ]


async def test_the_same_address_and_port_is_one_clock_and_the_first_name_wins(
    install: Install,
) -> None:
    # "b" is reported and resolved first, but "a" sorts first.
    install(
        service("b", properties={b"name": b"two"}),
        service("a", properties={b"name": b"one"}, at=0.05),
    )

    assert [clock.hostname for clock in await discover_mdns_async(TIMEOUT)] == ["one"]


async def test_no_more_than_the_limit_of_clocks_is_returned_and_looked_at(
    install: Install,
) -> None:
    many = [
        service(f"c{number}", addresses=[f"10.1.{number // 256}.{number % 256}"])
        for number in range(MAX_RESULTS + 40)
    ]
    mdns = install(*many)

    found = await discover_mdns_async(1.0)

    assert len(found) == MAX_RESULTS
    assert len(mdns.requests) == MAX_RESULTS


async def test_a_service_that_never_resolves_is_dropped_at_the_deadline(
    install: Install,
) -> None:
    mdns = install(service("good"), service("silent", resolves=False))
    loop = asyncio.get_running_loop()
    start = loop.time()

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.hostname for clock in found] == ["clock.example"]
    assert loop.time() - start < TIMEOUT + 0.3
    assert mdns.cancelled_requests == [f"silent.{MDNS_SERVICE}"]


async def test_a_service_that_resolves_after_the_deadline_is_dropped(
    install: Install,
) -> None:
    install(service(resolve_after=5.0))

    assert await discover_mdns_async(TIMEOUT) == []


async def test_a_service_that_is_removed_in_the_window_is_dropped(
    install: Install,
) -> None:
    install(
        service(),
        service(at=0.1, change=ServiceStateChange.Removed),
    )

    assert await discover_mdns_async(TIMEOUT) == []


async def test_a_service_that_is_updated_in_the_window_is_resolved_again(
    install: Install,
) -> None:
    install(
        service(addresses=["192.0.2.10"]),
        service(at=0.1, change=ServiceStateChange.Updated, addresses=["192.0.2.30"]),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.30"]


async def test_an_update_near_the_deadline_keeps_the_clock_that_was_resolved(
    install: Install,
) -> None:
    install(
        service(addresses=["192.0.2.10"]),
        service(
            at=TIMEOUT - 0.05,
            change=ServiceStateChange.Updated,
            addresses=["192.0.2.30"],
            resolves=False,
        ),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.10"]


async def test_an_update_that_resolves_replaces_the_earlier_clock(
    install: Install,
) -> None:
    install(
        service(addresses=["192.0.2.10"]),
        service(
            at=0.1,
            change=ServiceStateChange.Updated,
            addresses=["192.0.2.30"],
            resolve_after=0.05,
        ),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.30"]


async def test_a_flood_of_updates_is_resolved_once_while_one_is_running(
    install: Install,
) -> None:
    mdns = install(
        service(resolve_after=0.2),
        *(
            service(at=0.01 + 0.001 * number, change=ServiceStateChange.Updated)
            for number in range(1, 100)
        ),
    )

    found = await discover_mdns_async(TIMEOUT)

    assert len(found) == 1
    assert len(mdns.requests) == 1


async def test_a_flood_of_updates_starts_a_limited_number_of_resolutions(
    install: Install,
) -> None:
    flood = _MAX_RESOLUTIONS + 300
    mdns = install(
        service(cached=True),
        *(
            service(
                at=0.0001 * number,
                change=ServiceStateChange.Updated,
                cached=True,
            )
            for number in range(1, flood)
        ),
    )

    found = await discover_mdns_async(1.0)

    assert len(found) == 1
    assert len(mdns.cache_loads) <= _MAX_RESOLUTIONS


async def test_a_flood_of_names_is_limited(install: Install) -> None:
    many = [
        service(f"c{number}", addresses=[f"10.2.{number // 256}.{number % 256}"])
        for number in range(_MAX_RESOLUTIONS + 100)
    ]
    mdns = install(*many)

    found = await discover_mdns_async(1.0)

    assert len(found) <= MAX_RESULTS
    assert len(mdns.cache_loads) <= MAX_RESULTS


async def test_a_resolution_that_fails_drops_only_that_service(
    install: Install, caplog: pytest.LogCaptureFixture
) -> None:
    install(
        service("good", addresses=["192.0.2.10"]),
        service(
            "bad",
            addresses=["192.0.2.11"],
            raises=RuntimeError("marker-192.0.2.77"),
        ),
    )
    caplog.set_level(logging.DEBUG)

    found = await discover_mdns_async(TIMEOUT)

    assert [clock.address for clock in found] == ["192.0.2.10"]
    assert "marker" not in caplog.text


async def test_a_failure_to_cancel_the_browser_still_closes_everything(
    install: Install,
) -> None:
    mdns = install(
        service("silent", resolves=False), fail_cancel=RuntimeError("marker")
    )

    with pytest.raises(RuntimeError, match="marker"):
        await discover_mdns_async(TIMEOUT)

    assert mdns.closed == 1
    assert mdns.cancelled_requests == [f"silent.{MDNS_SERVICE}"]


async def test_two_calls_in_a_row_use_two_instances(install: Install) -> None:
    mdns = install(service())

    first = await discover_mdns_async(0.1)
    second = await discover_mdns_async(0.1)

    assert first == second
    assert (mdns.created, mdns.closed) == (2, 2)


@pytest.mark.parametrize(
    "timeout", [0, -1, float("nan"), float("inf"), True, "2", None, 61, 10**400]
)
async def test_a_wrong_timeout_is_refused_before_anything_is_created(
    install: Install, monkeypatch: pytest.MonkeyPatch, timeout: object
) -> None:
    mdns = install(service())
    loaded: list[None] = []

    def load() -> object:
        loaded.append(None)
        return mdns.api()

    monkeypatch.setattr("awtrixng.discovery._load_zeroconf", load)

    with pytest.raises(ValueError, match="timeout"):
        await discover_mdns_async(timeout)  # type: ignore[arg-type]

    assert loaded == []
    assert mdns.created == 0


async def test_a_wrong_timeout_is_named_without_its_value(install: Install) -> None:
    install(service())

    with pytest.raises(ValueError, match="timeout") as raised:
        await discover_mdns_async("marker-value")  # type: ignore[arg-type]

    assert "marker-value" not in str(raised.value)


async def test_a_failure_to_start_is_a_discovery_error(
    install: Install, caplog: pytest.LogCaptureFixture
) -> None:
    mdns = install(service(), fail_start=OSError("marker-192.0.2.77"))
    caplog.set_level(logging.DEBUG)

    with pytest.raises(DiscoveryError) as raised:
        await discover_mdns_async(TIMEOUT)

    assert isinstance(raised.value.__cause__, OSError)
    assert "OSError" in str(raised.value)
    assert "marker" not in str(raised.value)
    assert "192.0.2.77" not in str(raised.value)
    assert "marker" not in caplog.text
    assert mdns.browsed == []


async def test_a_runtime_error_at_the_start_is_a_discovery_error(
    install: Install,
) -> None:
    mdns = install(service(), fail_start=RuntimeError("marker-192.0.2.77"))

    with pytest.raises(DiscoveryError, match="RuntimeError") as raised:
        await discover_mdns_async(TIMEOUT)

    assert isinstance(raised.value.__cause__, RuntimeError)
    assert "marker" not in str(raised.value)
    assert mdns.browsed == []


async def test_a_failure_of_the_browser_closes_zeroconf(install: Install) -> None:
    mdns = install(service(), fail_browser=OSError("marker-192.0.2.77"))

    with pytest.raises(DiscoveryError, match="OSError") as raised:
        await discover_mdns_async(TIMEOUT)

    assert "marker" not in str(raised.value)
    assert (mdns.created, mdns.closed) == (1, 1)


async def test_cancellation_closes_the_browser_and_zeroconf(install: Install) -> None:
    mdns = install(service(), service("silent", resolves=False))
    task = asyncio.ensure_future(discover_mdns_async(30))
    await asyncio.sleep(0.1)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert (mdns.created, mdns.closed, mdns.browsers_cancelled) == (1, 1, 1)
    assert mdns.cancelled_requests == [f"silent.{MDNS_SERVICE}"]


async def test_the_markers_of_a_clock_are_not_logged(
    install: Install, caplog: pytest.LogCaptureFixture
) -> None:
    install(
        service(
            "marker-instance",
            addresses=["192.0.2.77"],
            properties={b"name": b"marker-name", b"id": b"marker-id"},
        )
    )
    caplog.set_level(logging.DEBUG)

    await discover_mdns_async(TIMEOUT)

    assert caplog.records == []


def test_the_real_names_of_zeroconf_are_loaded_without_creating_anything() -> None:
    zeroconf_asyncio = pytest.importorskip("zeroconf.asyncio")

    api = _load_zeroconf()

    assert api.AsyncZeroconf is zeroconf_asyncio.AsyncZeroconf
    assert api.AsyncServiceBrowser is zeroconf_asyncio.AsyncServiceBrowser
    assert api.AsyncServiceInfo is zeroconf_asyncio.AsyncServiceInfo
    assert api.IPVersion.V4Only
    assert api.ServiceStateChange.Added


async def test_a_missing_zeroconf_is_an_import_error_with_the_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "zeroconf", None)
    monkeypatch.setitem(sys.modules, "zeroconf.asyncio", None)

    with pytest.raises(ImportError, match=r"awtrixng\[mdns\]") as raised:
        await discover_mdns_async(TIMEOUT)

    assert str(raised.value) == MDNS_EXTRA_HINT
    assert isinstance(raised.value.__cause__, ImportError)


async def test_a_missing_zeroconf_does_not_stop_the_udp_discovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "zeroconf", None)
    monkeypatch.setitem(sys.modules, "zeroconf.asyncio", None)

    request_port, reply_port = free_udp_ports(2)
    found = discover(
        0.05,
        "127.0.0.1",
        request_port=request_port,
        reply_port=reply_port,
    )

    assert found == []


def test_the_module_is_imported_without_zeroconf() -> None:
    code = (
        "import sys\n"
        "sys.modules['zeroconf'] = None\n"
        "sys.modules['zeroconf.asyncio'] = None\n"
        "import awtrixng.discovery\n"
    )

    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
