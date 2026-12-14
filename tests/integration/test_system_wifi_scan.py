"""Tests of the Wi-Fi scan against awtrix-linux.

Every test starts a container of its own from the image of the harness, checks
that it is a program of this computer and removes it afterwards, also if the test
fails. Nothing here writes to the program in ``AWTRIX_LINUX_URL``. The test that
switches a login on carries the comment ``WRITE``, as a convention of this
folder. All tests need the docker command and the image, and are skipped without
them.

awtrix-linux has no Wi-Fi interface and answered every request with an empty list
at once, never with the answer that a scan is going on, so the tests check that
and nothing else: the entries of the list, the repeated requests of a scan and
the names of networks are not covered, and no name is ever printed. The repeated
requests are checked without a network in the other tests. These tests ran
against awtrix-linux only; no hardware clock was used.
"""

import time
from collections.abc import Iterator

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AuthenticationError, AwtrixClient
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-wifi-scan-test"
_USER = "scan-user"
_PASSWORD = "scan-made-up-password"
# What an answer of the program may take at most, as a loose bound.
_QUICK = 5.0


class _Box:
    """The address of a container of its own and the kind of client to use."""

    def __init__(self, url: str, kind: str) -> None:
        self.url = url
        self.kind = kind

    def client(
        self, username: str | None = None, password: str | None = None
    ) -> _Clock:
        if self.kind == "sync":
            return AwtrixClient(self.url, username=username, password=password)
        return AsyncAwtrixClient(self.url, username=username, password=password)

    def switch_login_on(self) -> int:
        """Switch a login on, and return the status."""
        body = {"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD}
        return httpx.put(self.url + "/api/v1/system", json=body, timeout=30).status_code


@pytest.fixture
def address() -> Iterator[str]:
    """Return the address of a container of its own, which is removed after."""
    with start_container(_NAME) as container:
        url = container.wait_until_answering()
        # Only a program of this computer is written to.
        check_target(url, allow_remote=False)
        yield url


@pytest.fixture(params=["sync", "async"])
def box(request: pytest.FixtureRequest, address: str) -> _Box:
    """Return a container of its own with the kind of client of the test."""
    return _Box(address, request.param)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AsyncAwtrixClient):
        await clock.aclose()
    else:
        clock.close()


async def test_the_scan_answers_with_an_empty_list_at_once(box: _Box) -> None:
    clock = box.client()
    try:
        started = time.monotonic()

        networks = await resolve(clock.system.wifi_scan())

        assert networks == []
        assert isinstance(networks, list)
        assert time.monotonic() - started < _QUICK
    finally:
        await _close(clock)


async def test_every_scan_answers_with_an_empty_list(box: _Box) -> None:
    clock = box.client()
    try:
        for _ in range(3):
            assert await resolve(clock.system.wifi_scan()) == []
    finally:
        await _close(clock)


async def test_a_short_timeout_is_enough_for_an_answer_at_once(box: _Box) -> None:
    clock = box.client()
    try:
        assert await resolve(clock.system.wifi_scan(timeout=1.0, interval=0.1)) == []
    finally:
        await _close(clock)


async def test_the_scan_does_not_change_the_cached_capabilities(box: _Box) -> None:
    clock = box.client()
    try:
        await resolve(clock.device.capabilities())
        cached = clock._capability_cache.value

        await resolve(clock.system.wifi_scan())

        assert clock._capability_cache.value is cached
    finally:
        await _close(clock)


async def test_the_scan_needs_the_login_when_one_is_on(box: _Box) -> None:
    # WRITE: switches a login on in a container of its own.
    assert box.switch_login_on() == 200
    anonymous = box.client()
    wrong = box.client(_USER, "wrong-made-up-password")
    right = box.client(_USER, _PASSWORD)
    try:
        with pytest.raises(AuthenticationError):
            await resolve(anonymous.system.wifi_scan())
        with pytest.raises(AuthenticationError):
            await resolve(wrong.system.wifi_scan())
        assert await resolve(right.system.wifi_scan()) == []
    finally:
        await _close(anonymous)
        await _close(wrong)
        await _close(right)
