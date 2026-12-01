"""Fixtures of the tests that run against awtrix-linux.

Every test of this folder is an integration test, and none runs before the
address of the program has been checked.
"""

import os
from collections.abc import AsyncIterator

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.integration.guard import ALLOW_REMOTE, check_target


def pytest_itemcollected(item: pytest.Item) -> None:
    """Mark every test of this folder, so that it is skipped without a server."""
    item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session", autouse=True)
def _checked_linux_url() -> str:
    """Return ``AWTRIX_LINUX_URL``, once it has passed the guard.

    If it does not, every test of this folder fails without running. This is a
    fixture of its own, so that a test that replaces ``linux_url`` does not
    remove the check.
    """
    url = os.environ["AWTRIX_LINUX_URL"]
    check_target(url, allow_remote=os.environ.get(ALLOW_REMOTE) == "1")
    return url


@pytest.fixture(scope="session")
def linux_url(_checked_linux_url: str) -> str:
    """Return the address of the program, which has been checked."""
    return _checked_linux_url


@pytest.fixture(params=["sync", "async"])
async def clock(
    request: pytest.FixtureRequest, linux_url: str, _checked_linux_url: str
) -> AsyncIterator[AwtrixClient | AsyncAwtrixClient]:
    """Return a client of the clock at ``linux_url``, once of each kind."""
    # A replaced linux_url can be an address that was not checked.
    if linux_url != _checked_linux_url:
        pytest.fail(
            "clock only connects to the checked AWTRIX_LINUX_URL: "
            "linux_url must not be replaced"
        )
    if request.param == "sync":
        with AwtrixClient(linux_url) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(linux_url) as async_client:
            yield async_client
