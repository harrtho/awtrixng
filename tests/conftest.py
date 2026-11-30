"""Shared pytest configuration."""

import os
from collections.abc import AsyncIterator
from typing import Any

import pytest

from tests.clients import AsyncDriver, Connect, Driver, Handler, SyncDriver, ok_answer

# A test with one of these markers runs only if at least one variable is set.
_REQUIRED_VARIABLES = {
    "integration": ("AWTRIX_LINUX_URL",),
    "hardware": ("AWTRIX_TC001_URL", "AWTRIX_TC002_URL"),
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip marked tests whose environment variables are not set."""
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
