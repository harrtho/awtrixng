"""Tests of waiting until the clock is online, against awtrix-linux.

A restart of the program, which is done with ``docker restart`` here, takes the
program away for a short time. Nothing is shared with the other tests of this
folder for that reason: each test that needs a container starts one of its own
from the image of the harness, published on a fixed port of the loopback address
so that the address of the program stays the same after the restart. The helpers
are in ``containers.py``. Every wait ends at a deadline of ``LIMIT`` seconds, and
so do the commands inside of it.

The tests that restart carry the comment ``WRITE``, as a convention of this
folder: they restart a container that is not the one in ``AWTRIX_LINUX_URL``.
Although the tests talk only to containers of their own and to a closed local
port, they carry the integration marker like every test of this folder, so they
run only if ``AWTRIX_LINUX_URL`` is set, which ``run.sh`` does.
All tests that use a container need the docker command and the image, and are
skipped without them, or if ``DOCKER_HOST`` names another computer.

Everything that these tests show was observed on awtrix-linux, not seen on a
clock. A restart of the container took the program away for about 0.1 to 0.15
seconds, which a restart of a clock does not have to resemble.
"""

import logging
import socket
import subprocess
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    ConnectionFailed,
    RequestTimeout,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    free_port,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-online-test"
_VERSION = "1.3.0"
_USER = "online"
_PASSWORD = "online-password"


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restarted.
        check_target(url, allow_remote=False)
        yield started, url


@asynccontextmanager
async def _open(
    kind: str,
    url: str,
    username: str | None = None,
    password: str | None = None,
) -> AsyncIterator[_Clock]:
    """Open a client of the kind that the test runs for, and close it after."""
    if kind == "sync":
        with AwtrixClient(url, username=username, password=password) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(
            url, username=username, password=password
        ) as async_client:
            yield async_client


@pytest.fixture(params=["sync", "async"])
async def online_clock(
    request: pytest.FixtureRequest,
    container: tuple[FixedPortContainer, str],
) -> AsyncIterator[tuple[FixedPortContainer, _Clock, str]]:
    """Return a container of its own, a client of it and its address."""
    started, url = container
    async with _open(request.param, url) as clock:
        yield started, clock, url


def _restart(container: FixedPortContainer) -> "subprocess.Popen[str]":
    """Start ``docker restart`` and return at once, without waiting for it."""
    return subprocess.Popen(
        ["docker", "restart", container.name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _finish(restart: "subprocess.Popen[str]") -> int:
    """Wait for ``docker restart`` and return its exit code, without raising.

    It is called from ``finally``, where an error would hide the one of the test.
    A command that takes too long is killed, which gives -9.
    """
    try:
        return restart.wait(timeout=30)
    except subprocess.TimeoutExpired:
        restart.kill()
        return restart.wait()


def _started_at(container: FixedPortContainer) -> str:
    return docker("inspect", "--format", "{{.State.StartedAt}}", container.name)


async def test_a_restart_is_waited_for_with_a_short_interval(
    online_clock: tuple[FixedPortContainer, _Clock, str],
) -> None:
    # WRITE: restarts a container of its own.
    container, clock, _ = online_clock
    started_before = _started_at(container)
    start = time.monotonic()

    restart = _restart(container)
    try:
        version = await resolve(
            clock.device.wait_until_online(
                timeout=LIMIT, interval=0.05, wait_for_offline=5.0
            )
        )
    finally:
        code = _finish(restart)
    elapsed = time.monotonic() - start

    assert code == 0
    assert version == _VERSION
    # The program was started again.
    assert _started_at(container) != started_before
    # The restart was noticed: the wait did not run out the 5 seconds of
    # wait_for_offline. It took about 0.2 seconds in the probes.
    assert elapsed < 3.0
    container.wait_until_answering()


async def test_a_restart_is_waited_for_with_the_default_interval(
    online_clock: tuple[FixedPortContainer, _Clock, str],
) -> None:
    # WRITE: restarts a container of its own.
    container, clock, _ = online_clock

    restart = _restart(container)
    try:
        version = await resolve(clock.device.wait_until_online(timeout=LIMIT))
    finally:
        code = _finish(restart)

    # Whether the restart was noticed depends on the moment of the attempts, so
    # only the version is checked.
    assert code == 0
    assert version == _VERSION
    container.wait_until_answering()


async def test_a_clock_that_is_online_ends_the_wait_at_once(
    online_clock: tuple[FixedPortContainer, _Clock, str],
) -> None:
    _, clock, _ = online_clock
    start = time.monotonic()

    version = await resolve(clock.device.wait_until_online(wait_for_offline=0.0))

    assert version == _VERSION
    assert time.monotonic() - start < 5.0


async def test_a_clock_that_stays_online_is_waited_for_as_long_as_asked(
    online_clock: tuple[FixedPortContainer, _Clock, str],
) -> None:
    _, clock, _ = online_clock
    start = time.monotonic()

    version = await resolve(clock.device.wait_until_online(wait_for_offline=2.0))

    elapsed = time.monotonic() - start
    assert version == _VERSION
    assert 1.9 <= elapsed < 10.0


async def test_the_capabilities_are_read_again_after_the_wait(
    online_clock: tuple[FixedPortContainer, _Clock, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, clock, _ = online_clock

    def reads() -> int:
        return sum(
            "/api/v1/capabilities answered" in record.getMessage()
            for record in caplog.records
        )

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        await resolve(clock.device.capabilities())
        await resolve(clock.device.capabilities())
        assert reads() == 1

        await resolve(clock.device.wait_until_online())
        await resolve(clock.device.capabilities())

        assert reads() == 2


def _closed_port() -> int:
    """Return a port of the loopback address that refuses connections now."""
    for _ in range(5):
        port = free_port()
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except OSError:
            return port
        # Another program answers on the port, so another one is picked.
    raise AssertionError("no closed port was found")


def _enable_login(url: str) -> None:
    answer = httpx.put(
        url + "/api/v1/system",
        json={"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD},
        timeout=5,
    )
    assert answer.status_code == 200


@pytest.fixture(params=["sync", "async"])
async def secured_clock(
    request: pytest.FixtureRequest,
    container: tuple[FixedPortContainer, str],
) -> AsyncIterator[tuple[str, str]]:
    """Return the kind of client and the address of a clock with a login."""
    _, url = container
    # The login is switched on after the platform was checked, which needs none.
    _enable_login(url)
    yield request.param, url


async def test_a_right_login_ends_the_wait_with_the_version(
    secured_clock: tuple[str, str],
) -> None:
    kind, url = secured_clock

    async with _open(kind, url, username=_USER, password=_PASSWORD) as clock:
        version = await resolve(clock.device.wait_until_online(timeout=LIMIT))

    assert version == _VERSION


async def test_a_wrong_login_ends_the_wait_at_once(
    secured_clock: tuple[str, str],
) -> None:
    kind, url = secured_clock
    start = time.monotonic()

    async with _open(kind, url, username=_USER, password="wrong") as clock:
        with pytest.raises(AuthenticationError):
            await resolve(clock.device.wait_until_online(timeout=LIMIT))

    assert time.monotonic() - start < 5.0


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def test_a_closed_port_ends_with_a_timeout_and_a_failed_connection(
    kind: str,
) -> None:
    # Nothing listens on the port, so every attempt is refused at once.
    url = f"http://127.0.0.1:{_closed_port()}"
    start = time.monotonic()

    async with _open(kind, url) as clock:
        with pytest.raises(RequestTimeout) as raised:
            await resolve(clock.device.wait_until_online(timeout=1.0, interval=0.2))

    assert isinstance(raised.value.__cause__, ConnectionFailed)
    assert 0.9 <= time.monotonic() - start < 10.0
