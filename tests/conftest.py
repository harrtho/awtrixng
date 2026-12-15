"""Shared pytest configuration."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.clients import AsyncDriver, Connect, Driver, Handler, SyncDriver, ok_answer
from tests.discovery_fake import guard_sends
from tests.mdns_fake import guard_zeroconf

# A test with the integration marker runs only if one of these variables is set.
_INTEGRATION_VARIABLES = ("AWTRIX_LINUX_URL",)
# A hardware test needs --hardware, and then one of these variables.
_HARDWARE_VARIABLES = ("AWTRIX_TC001_URL", "AWTRIX_TC002_URL")
# Only the tests in these folders have the marker of the same name. They are
# checked there before they talk to a server or to a clock.
_FOLDERS = {
    "integration": Path(__file__).parent / "integration",
    "hardware": Path(__file__).parent / "hardware",
}


@pytest.fixture(autouse=True)
def refused_datagrams(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[object]]:
    """Fail any test that sends a datagram beyond the loopback network.

    The discovery is a broadcast, so no test of the whole suite may reach a
    destination that is not on the loopback network, even by mistake. A test
    that provokes a refusal on purpose empties the list it is given.
    """
    refused = guard_sends(monkeypatch)
    yield refused
    assert refused == [], "a test sent a datagram beyond the loopback network"


@pytest.fixture(autouse=True)
def refused_zeroconf(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Fail any test that starts the real zeroconf.

    Starting it binds UDP port 5353 and joins the multicast group of mDNS before
    anything is sent, so the guard of the datagrams is not enough. A test that
    provokes a refusal on purpose empties the list it is given.
    """
    refused = guard_zeroconf(monkeypatch)
    yield refused
    assert refused == [], "a test started the real zeroconf"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the options that let the tests talk to real clocks."""
    group = parser.getgroup("awtrixng", "tests with real clocks")
    group.addoption(
        "--hardware",
        action="store_true",
        default=False,
        help="run the tests in tests/hardware, which read from the clocks that "
        "AWTRIX_TC001_URL and AWTRIX_TC002_URL name",
    )
    group.addoption(
        "--hardware-writes",
        action="store_true",
        default=False,
        help="let the tests in tests/hardware also change those clocks, within "
        "limits; needs --hardware",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Refuse ``--hardware-writes`` without ``--hardware``."""
    if config.getoption("--hardware-writes") and not config.getoption("--hardware"):
        raise pytest.UsageError("--hardware-writes needs --hardware")


def _refuse_misplaced_tests(items: list[pytest.Item]) -> None:
    """Stop the run if a test outside of its folder has a marker of a folder."""
    for marker, folder in _FOLDERS.items():
        misplaced = [
            item.nodeid
            for item in items
            if item.get_closest_marker(marker) and not item.path.is_relative_to(folder)
        ]
        if misplaced:
            raise pytest.UsageError(
                f"only tests in tests/{marker} may have the {marker} marker, "
                f"as only they are checked before they run: {', '.join(misplaced)}"
            )


def _skip_reason(marker: str, config: pytest.Config) -> str | None:
    """Return why the tests with a marker are skipped, or ``None`` if they run."""
    variables: tuple[str, ...]
    if marker == "hardware":
        # A variable alone must never let a test reach a clock.
        if not config.getoption("--hardware"):
            return "needs --hardware, a variable alone does not run it"
        variables = _HARDWARE_VARIABLES
    else:
        variables = _INTEGRATION_VARIABLES
    if any(os.environ.get(variable) for variable in variables):
        return None
    return f"{' or '.join(variables)} is not set"


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Check where marked tests are, and skip them unless they may run.

    An integration test needs its variable. A hardware test needs
    ``--hardware`` and one of its variables.
    """
    _refuse_misplaced_tests(items)
    for marker in _FOLDERS:
        reason = _skip_reason(marker, config)
        if reason is None:
            continue
        skip = pytest.mark.skip(reason=reason)
        for item in items:
            if item.get_closest_marker(marker):
                item.add_marker(skip)


@pytest.fixture(params=[SyncDriver, AsyncDriver], ids=["sync", "async"])
async def connect(request: pytest.FixtureRequest) -> AsyncIterator[Connect]:
    """Return a function that creates a client, once of each kind.

    A test that uses it runs against both clients, which are closed afterwards.
    """
    drivers: list[Driver] = []

    def create(
        handler: Handler = ok_answer, host: str = "clock.invalid", **options: Any
    ) -> Driver:
        driver: Driver = request.param(handler, host, **options)
        drivers.append(driver)
        return driver

    yield create
    for driver in drivers:
        await driver.close()
