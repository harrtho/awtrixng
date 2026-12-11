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


def _own_url() -> str:
    """Return the address of the program that this process takes.

    ``AWTRIX_LINUX_URLS`` lists one address per worker of pytest-xdist, as the
    harness starts one program for each, and worker ``gw3`` takes the fourth.
    Empty entries, such as the one after a trailing comma, are dropped. The list
    must not name an address twice, as two workers would share a program and
    change what the other one reads. Without that list, ``AWTRIX_LINUX_URL`` is
    the only address. A process that is no worker takes the first address.
    """
    listed = os.environ.get("AWTRIX_LINUX_URLS", "")
    urls = [url.strip() for url in listed.split(",") if url.strip()]
    if not urls:
        urls = [os.environ["AWTRIX_LINUX_URL"]]
    if len(set(urls)) != len(urls):
        pytest.fail(f"AWTRIX_LINUX_URLS names an address twice: {', '.join(urls)}")
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if worker is None:
        return urls[0]
    digits = worker.removeprefix("gw")
    if not worker.startswith("gw") or not digits.isascii() or not digits.isdigit():
        pytest.fail(f"the worker {worker!r} is not named gw followed by a number")
    number = int(digits)
    if number >= len(urls):
        pytest.fail(
            f"worker {worker} has no program of its own: {len(urls)} "
            "address(es) in AWTRIX_LINUX_URLS or AWTRIX_LINUX_URL, "
            "one is needed for each worker"
        )
    return urls[number]


@pytest.fixture(scope="session", autouse=True)
def _checked_linux_url() -> str:
    """Return the address of the program of this worker, once it was checked.

    If it does not, every test of this folder fails without running. This is a
    fixture of its own, so that a test that replaces ``linux_url`` does not
    remove the check. Every worker checks its own address.
    """
    url = _own_url()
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
