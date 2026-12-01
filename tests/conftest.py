"""Shared pytest configuration."""

import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from tests.clients import AsyncDriver, Connect, Driver, Handler, SyncDriver, ok_answer

# A test with one of these markers runs only if at least one variable is set.
_REQUIRED_VARIABLES = {
    "integration": ("AWTRIX_LINUX_URL",),
    "hardware": ("AWTRIX_TC001_URL", "AWTRIX_TC002_URL"),
}
# Only the tests in this folder are checked before they talk to a server.
_INTEGRATION_FOLDER = Path(__file__).parent / "integration"


def _refuse_misplaced_integration_tests(items: list[pytest.Item]) -> None:
    """Stop the run if a test outside of the integration folder is marked as one."""
    misplaced = [
        item.nodeid
        for item in items
        if item.get_closest_marker("integration")
        and not item.path.is_relative_to(_INTEGRATION_FOLDER)
    ]
    if misplaced:
        raise pytest.UsageError(
            "only tests in tests/integration may have the integration marker, "
            f"as only they are checked before they run: {', '.join(misplaced)}"
        )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Check where integration tests are, and skip marked tests.

    A marked test is skipped if its environment variables are not set.
    """
    _refuse_misplaced_integration_tests(items)
    for marker, variables in _REQUIRED_VARIABLES.items():
        if any(os.environ.get(variable) for variable in variables):
            continue
        skip = pytest.mark.skip(reason=f"{' or '.join(variables)} is not set")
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
