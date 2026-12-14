"""Tests of ``maintenance.factory_reset`` against awtrix-linux.

A factory reset empties the data folder and restarts the program: awtrix-linux
answers, and then its process ends. Nothing is shared with the other tests of
this folder for that reason. Each test starts a container of its own from the
image of the harness, with the restart policy ``unless-stopped``, published on
a fixed port of the loopback address so that the address of the program stays
the same after the restart. The helpers are in ``containers.py``. Never the
program of ``AWTRIX_LINUX_URL`` is reset. Docker delays the restarts of a
container more and more, so a container is used for one reset only, and every
wait ends at a deadline of ``LIMIT`` seconds.

The tests that reset or could reset carry the comment ``WRITE``, as a convention
of this folder. All tests need the docker command and the image, and are skipped
without them, or if ``DOCKER_HOST`` names another computer.

awtrix-linux has no hotspot and no setup mode: it restarts at the same address,
with a data folder of a new clock. Nothing here was seen on a clock.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    ConfirmationRequiredError,
    SettingsUpdate,
)
from tests.clients import resolve
from tests.integration.containers import (
    FixedPortContainer,
    docker,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-factory-test"
_USER = "factory"
_PASSWORD = "factory-password"
_ICON = "factory-test.gif"
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
# How long a restart that should not happen is waited for. A restart began within
# about 0.25 seconds of the answer.
_QUIET = 1.5


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is reset.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def _open(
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
    opened = _open(kind, url)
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


def _status(url: str, path: str) -> int:
    """Return the status of an unauthenticated GET, without the library."""
    return httpx.get(url + path, timeout=5).status_code


def _started_at(container: FixedPortContainer) -> str:
    return docker("inspect", "--format", "{{.State.StartedAt}}", container.name)


async def _icons(clock: _Clock) -> list[str]:
    listed = await resolve(clock.files.list("/ICONS"))
    return sorted(file.name for file in listed.files if file.name is not None)


async def test_a_factory_reset_restarts_the_program_and_erases_the_data(
    kind: str, container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: resets a container of its own.
    started, url = container
    brightness = (await resolve(clock.settings.get())).brightness
    changed = 33 if brightness != 33 else 34
    await resolve(clock.settings.update(SettingsUpdate(brightness=changed)))
    await resolve(clock.files.upload(_GIF, "/ICONS", _ICON))
    _enable_login(url)
    login = _open(kind, url, username=_USER, password=_PASSWORD)
    restarts_before = started.restarts()
    started_before = _started_at(started)
    assert _ICON in await _icons(login)

    try:
        result = await resolve(
            login.maintenance.factory_reset(confirm=True)  # type: ignore[func-returns-value]
        )
    finally:
        await _close(login)
    started.wait_for_restart(restarts_before)

    assert result is None
    assert started.restarts() == restarts_before + 1
    assert _started_at(started) != started_before
    # The login was erased too, so no login is needed any more.
    assert _status(url, "/api/v1/settings") == 200
    assert (await resolve(clock.settings.get())).brightness == brightness
    assert await _icons(clock) == []


async def test_a_factory_reset_without_confirmation_sends_nothing(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: could reset a container of its own, and must not.
    started, _ = container
    await resolve(clock.settings.update(SettingsUpdate(brightness=33)))
    restarts_before = started.restarts()
    started_before = _started_at(started)

    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.factory_reset())
    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.factory_reset(confirm=1))  # type: ignore[arg-type]
    await asyncio.sleep(_QUIET)

    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before
    assert (await resolve(clock.settings.get())).brightness == 33


async def test_the_capabilities_are_read_again_after_a_factory_reset(
    container: tuple[FixedPortContainer, str],
    clock: _Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # WRITE: resets a container of its own.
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

        await resolve(clock.maintenance.factory_reset(confirm=True))
        started.wait_for_restart(restarts_before)
        capabilities = await resolve(clock.device.capabilities())

        assert reads() == 2
    assert capabilities.platform.id == "linux"


async def test_a_wrong_login_raises_and_resets_nothing(
    kind: str, container: tuple[FixedPortContainer, str]
) -> None:
    # WRITE: could reset a container of its own, and must not.
    started, url = container
    _enable_login(url)
    restarts_before = started.restarts()
    started_before = _started_at(started)
    wrong = _open(kind, url, username=_USER, password="wrong")
    try:
        with pytest.raises(AuthenticationError):
            await resolve(wrong.maintenance.factory_reset(confirm=True))
    finally:
        await _close(wrong)
    await asyncio.sleep(_QUIET)

    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before
    # The login is still on.
    assert _status(url, "/api/v1/settings") == 401
