"""A fake zeroconf for the tests of the mDNS discovery, and a guard against it.

Nothing here opens a socket. ``guard_zeroconf`` makes the real classes of
zeroconf refuse to start, as constructing one binds UDP port 5353 and joins the
multicast group of mDNS before anything is sent. ``FakeMdns`` stands in for the
package and plays a script of services into the handler of the browser.
"""

import asyncio
import enum
import importlib.metadata
import importlib.util
import ipaddress
from collections.abc import Callable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest


def guard_zeroconf(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Make the real zeroconf refuse to start, and return the refused attempts.

    Nothing happens if the package is not installed. The refused attempts are
    returned in a list, so that a test can fail even if the code under test
    swallowed the error.
    """
    attempts: list[str] = []
    if importlib.util.find_spec("zeroconf") is None:
        return attempts

    def refuse(name: str) -> Callable[..., None]:
        def start(*arguments: Any, **keywords: Any) -> None:
            attempts.append(name)
            raise AssertionError(f"a test started {name}, which opens the network")

        return start

    try:
        import zeroconf
        import zeroconf._core
        import zeroconf._utils.net
        import zeroconf.asyncio

        # The sockets are made by the last three, which the core calls by the
        # names that it imported them under.
        for owner, attribute, name in (
            (zeroconf.Zeroconf, "__init__", "Zeroconf"),
            (zeroconf.asyncio.AsyncZeroconf, "__init__", "AsyncZeroconf"),
            (zeroconf._core, "create_sockets", "create_sockets"),
            (zeroconf._utils.net, "create_sockets", "net.create_sockets"),
            (zeroconf._utils.net, "new_socket", "new_socket"),
        ):
            monkeypatch.setattr(owner, attribute, refuse(name))
    except (ImportError, AttributeError) as error:
        pytest.fail(
            "the guard cannot patch the internals of zeroconf "
            f"{importlib.metadata.version('zeroconf')}, which seem to have changed "
            f"({type(error).__name__}: {error}); adapt guard_zeroconf, and see "
            "tests/test_zeroconf_contract.py",
            pytrace=False,
        )
    return attempts


class ServiceStateChange(enum.Enum):
    """The state changes that the browser reports."""

    Added = 1
    Removed = 2
    Updated = 3


class IPVersion(enum.Enum):
    """The IP versions that zeroconf knows."""

    V4Only = 1
    V6Only = 2
    All = 3


@dataclass
class FakeService:
    """A service that the fake network offers.

    ``at`` is the time in seconds after the start of the browser at which the
    ``change`` is reported. ``resolves`` tells whether the records arrive, and
    ``resolve_after`` how long they take. ``cached`` makes them available at once.
    """

    name: str
    port: int | None = 80
    addresses: list[str] = field(default_factory=lambda: ["192.0.2.10"])
    properties: dict[bytes, bytes | None] = field(default_factory=dict)
    server: str | None = None
    at: float = 0.0
    change: ServiceStateChange = ServiceStateChange.Added
    resolves: bool = True
    resolve_after: float = 0.0
    cached: bool = False


class FakeServiceInfo:
    """Stands in for ``AsyncServiceInfo``."""

    def __init__(self, type_: str, name: str, *, mdns: "FakeMdns") -> None:
        self.type = type_
        self.name = name
        self._mdns = mdns
        self._service = mdns.service(name)
        self.port: int | None = None
        self.server: str | None = None
        self.properties: dict[bytes, bytes | None] = {}
        self._addresses: list[str] = []

    def _fill(self) -> None:
        self.port = self._service.port
        self.server = self._service.server
        self.properties = dict(self._service.properties)
        self._addresses = list(self._service.addresses)

    def load_from_cache(self, zc: object) -> bool:
        self._mdns.cache_loads.append(self.name)
        if not self._service.cached:
            return False
        self._fill()
        return True

    async def async_request(self, zc: object, timeout: float) -> bool:
        """Wait like zeroconf does, in milliseconds, and give the records or not."""
        self._mdns.requests.append((self.name, timeout))
        try:
            if not self._service.resolves:
                await asyncio.sleep(timeout / 1000)
                return False
            await asyncio.sleep(min(self._service.resolve_after, timeout / 1000))
            if self._service.resolve_after > timeout / 1000:
                return False
            self._fill()
            return True
        except asyncio.CancelledError:
            self._mdns.cancelled_requests.append(self.name)
            raise

    def parsed_addresses(self, version: IPVersion = IPVersion.All) -> list[str]:
        wanted = {
            IPVersion.V4Only: [4],
            IPVersion.V6Only: [6],
            IPVersion.All: [4, 6],
        }[version]
        return [
            address
            for address in self._addresses
            if ipaddress.ip_address(address).version in wanted
        ]


class FakeBrowser:
    """Stands in for ``AsyncServiceBrowser`` and plays the script of the network."""

    def __init__(
        self,
        zeroconf: object,
        type_: str,
        handlers: list[Callable[..., None]],
        *,
        mdns: "FakeMdns",
    ) -> None:
        self._mdns = mdns
        mdns.browsed.append(type_)
        loop = asyncio.get_running_loop()

        def report(handler: Callable[..., None], service: FakeService) -> None:
            handler(
                zeroconf=zeroconf,
                service_type=type_,
                name=service.name,
                state_change=service.change,
            )

        self._timers = [
            loop.call_later(service.at, report, handler, service)
            for service in mdns.services
            for handler in handlers
        ]

    async def async_cancel(self) -> None:
        self._mdns.browsers_cancelled += 1
        for timer in self._timers:
            timer.cancel()


class FakeZeroconf:
    """The core object that the browser and the infos are given."""


class FakeAsyncZeroconf:
    """Stands in for ``AsyncZeroconf``."""

    def __init__(self, *, mdns: "FakeMdns", **keywords: Any) -> None:
        self._mdns = mdns
        mdns.created += 1
        mdns.start_keywords.append(keywords)
        if mdns.fail_start is not None:
            raise mdns.fail_start
        self.zeroconf = FakeZeroconf()

    async def async_close(self) -> None:
        self._mdns.closed += 1


class FakeMdns:
    """A scripted network of services, and the record of what was done to it.

    ``api()`` gives the object that ``_load_zeroconf`` returns. A script is the
    list of ``services``, each reported at its own time.
    """

    def __init__(
        self,
        services: list[FakeService] | None = None,
        fail_start: OSError | None = None,
    ) -> None:
        self.services = services or []
        self.fail_start = fail_start
        self.created = 0
        self.closed = 0
        self.browsers_cancelled = 0
        self.browsed: list[str] = []
        self.start_keywords: list[dict[str, Any]] = []
        self.cache_loads: list[str] = []
        self.requests: list[tuple[str, float]] = []
        self.cancelled_requests: list[str] = []

    def service(self, name: str) -> FakeService:
        """Return the service with this name."""
        return next(service for service in self.services if service.name == name)

    def api(self) -> Any:
        """Return the stand-in for the lazily imported zeroconf names."""
        mdns = self

        def make_zeroconf(**keywords: Any) -> FakeAsyncZeroconf:
            return FakeAsyncZeroconf(mdns=mdns, **keywords)

        def make_browser(
            zeroconf: object, type_: str, handlers: list[Callable[..., None]]
        ) -> FakeBrowser:
            return FakeBrowser(zeroconf, type_, handlers, mdns=mdns)

        def make_info(type_: str, name: str) -> FakeServiceInfo:
            return FakeServiceInfo(type_, name, mdns=mdns)

        return SimpleNamespace(
            AsyncZeroconf=make_zeroconf,
            AsyncServiceBrowser=make_browser,
            AsyncServiceInfo=make_info,
            ServiceStateChange=ServiceStateChange,
            IPVersion=IPVersion,
        )
