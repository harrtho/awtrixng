"""Tests of ``device.reboot`` and ``device.sleep`` against awtrix-linux.

A reboot restarts the program: awtrix-linux answers, and then its process ends.
Nothing is shared with the other tests of this folder for that reason. Each test
starts a container of its own from the image of the harness, with the restart
policy ``unless-stopped``, published on a fixed port of the loopback address so
that the address of the program stays the same after the restart. The helpers are
in ``containers.py``. Never the program of ``AWTRIX_LINUX_URL`` is asked to
restart. Docker delays the restarts of a container more and more, so a container
is used for one restart only, and every wait ends at a deadline of ``LIMIT``
seconds.

The tests that restart or could restart carry the comment ``WRITE``, as a
convention of this folder. All tests need the docker command and the image, and
are skipped without them, or if ``DOCKER_HOST`` names another computer.

awtrix-linux has no deep sleep: it answered the sleep route with 200 and restarted
its program, as a TC002 is said to do. So the sleep is only checked to be refused
for the platform ``linux``, before anything is sent. Nothing here was seen on a
clock.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    UnsupportedFeatureError,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-power-test"
_VERSION = "1.3.0"
_USER = "power"
_PASSWORD = "power-password"
# How long a restart that should not happen is waited for. A restart began within
# about 0.1 seconds of the answer in the probes.
_QUIET = 1.5


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restarted.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def _open(
    kind: str, url: str, username: str | None = None, password: str | None = None
) -> _Clock:
    if kind == "sync":
        return AwtrixClient(url, username=username, password=password)
    return AsyncAwtrixClient(url, username=username, password=password)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def clock(
    kind: str, container: tuple[FixedPortContainer, str]
) -> AsyncIterator[_Clock]:
    _, url = container
    opened = await _open(kind, url)
    try:
        yield opened
    finally:
        await _close(opened)


def _enable_login(url: str) -> None:
    answer = httpx.put(
        url + "/api/v1/system",
        json={"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD},
        timeout=5,
    )
    assert answer.status_code == 200


def _started_at(container: FixedPortContainer) -> str:
    return docker("inspect", "--format", "{{.State.StartedAt}}", container.name)


async def test_a_reboot_restarts_the_program_and_is_waited_for(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: restarts a container of its own.
    started, _ = container
    restarts_before = started.restarts()
    started_before = _started_at(started)

    result = await resolve(clock.device.reboot())  # type: ignore[func-returns-value]
    version = await resolve(
        clock.device.wait_until_online(
            timeout=LIMIT, interval=0.05, wait_for_offline=5.0
        )
    )
    started.wait_for_restart(restarts_before)

    assert result is None
    assert version == _VERSION
    assert started.restarts() == restarts_before + 1
    assert _started_at(started) != started_before


async def test_the_capabilities_are_read_again_after_a_reboot(
    container: tuple[FixedPortContainer, str],
    clock: _Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # WRITE: restarts a container of its own.
    started, _ = container
    restarts_before = started.restarts()

    def reads() -> int:
        return sum(
            "/api/v1/capabilities answered" in record.getMessage()
            for record in caplog.records
        )

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        await resolve(clock.device.capabilities())
        await resolve(clock.device.capabilities())
        assert reads() == 1

        await resolve(clock.device.reboot())
        started.wait_for_restart(restarts_before)
        capabilities = await resolve(clock.device.capabilities())

        assert reads() == 2
    assert capabilities.platform.id == "linux"


async def test_a_wrong_login_raises_and_restarts_nothing(
    kind: str, container: tuple[FixedPortContainer, str]
) -> None:
    # WRITE: could restart a container of its own, and must not.
    started, url = container
    _enable_login(url)
    restarts_before = started.restarts()
    started_before = _started_at(started)
    wrong = await _open(kind, url, username=_USER, password="wrong")
    try:
        with pytest.raises(AuthenticationError):
            await resolve(wrong.device.reboot())
    finally:
        await _close(wrong)
    await asyncio.sleep(_QUIET)

    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before


async def test_a_sleep_is_refused_for_linux_and_restarts_nothing(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: could restart a container of its own, and must not.
    started, _ = container
    restarts_before = started.restarts()
    started_before = _started_at(started)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(clock.device.sleep(1000))
    await asyncio.sleep(_QUIET)

    assert (caught.value.feature, caught.value.platform) == ("deep sleep", "linux")
    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before


_BAD_DURATIONS = [
    0,
    -1,
    2**31,
    True,
    1.5,
    "1000",
    None,
    timedelta(microseconds=1500),
]


async def test_a_bad_duration_raises_before_anything_is_sent(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: could restart a container of its own, and must not. One container
    # serves all durations, as none of them may reach it.
    started, _ = container
    restarts_before = started.restarts()
    started_before = _started_at(started)

    for duration in _BAD_DURATIONS:
        with pytest.raises(ValueError, match="duration"):
            await resolve(clock.device.sleep(duration))  # type: ignore[arg-type]
    await asyncio.sleep(_QUIET)

    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before
