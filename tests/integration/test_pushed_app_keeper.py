"""Tests of the pushed app keepers against awtrix-linux.

Every test restarts the program, so each one starts a container of its own from
the image of the harness, with the restart policy ``unless-stopped``, published on
a fixed port of the loopback address, as ``test_device_power.py`` does. A restart
of the program of ``AWTRIX_LINUX_URL`` is never asked for. Docker delays the
restarts of a container more and more, so a container is used for one restart.
The tests that restart carry the comment ``WRITE``. All tests need the docker
command and the image, and are skipped without them, or if ``DOCKER_HOST`` names
another computer.

What was seen with these tests is what awtrix-linux does, and not what a clock
does: the apps and the held notifications are gone after a restart of the
program, the keeper pushes them again in the order of its memory, and the clock
lists them in that order after the apps that came first. Nothing here was seen on
a TC001 or a TC002. The lifetime that is pushed again is not read back, as the
clock does not report it: the tests only show that an app of a short lifetime is
not pushed again once that lifetime is over.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AsyncPushedAppKeeper,
    AwtrixClient,
    NotFoundError,
    Notification,
    PushedApp,
    PushedAppKeeper,
    RepushResult,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient
_Keeper = PushedAppKeeper | AsyncPushedAppKeeper

_NAME = "awtrixng-keeper-test"
# The restart of the program is noticed with a short interval, see
# ``DeviceResource.wait_until_online``.
_INTERVAL = 0.05
_WAIT_FOR_OFFLINE = 5.0


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restarted.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
async def kept(
    request: pytest.FixtureRequest, container: tuple[FixedPortContainer, str]
) -> AsyncIterator[tuple[_Clock, _Keeper]]:
    """Return a client of the container and a keeper of it."""
    _, url = container
    if request.param == "sync":
        with AwtrixClient(url) as sync_client:
            yield sync_client, PushedAppKeeper(sync_client)
    else:
        async with AsyncAwtrixClient(url) as async_client:
            yield async_client, AsyncPushedAppKeeper(async_client)


async def _pushed_names(clock: _Clock) -> list[str]:
    """Return the names of the pushed apps of the clock, in its order."""
    apps = await resolve(clock.apps.list())
    return [app.name for app in apps if app.origin == "pushed" and app.present]


async def _reboot(keeper: _Keeper) -> RepushResult:
    return await resolve(
        keeper.reboot(
            timeout=LIMIT, interval=_INTERVAL, wait_for_offline=_WAIT_FOR_OFFLINE
        )
    )


async def test_the_apps_come_back_in_the_order_of_the_memory(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    started, _ = container
    clock, keeper = kept
    restarts_before = started.restarts()
    for name in ("c", "a", "b"):
        await resolve(keeper.push(name, PushedApp(text=name.upper())))
    await resolve(keeper.push_many("g", [PushedApp(text="G0"), PushedApp(text="G1")]))
    await resolve(keeper.push("a", PushedApp(text="A again")))
    before = await _pushed_names(clock)

    result = await _reboot(keeper)

    assert started.restarts() == restarts_before + 1
    assert before == ["c", "a", "b", "g0", "g1"]
    assert (result.pushed, result.failed) == (4, 0)
    assert await _pushed_names(clock) == before


async def test_a_restart_by_the_client_loses_the_apps_until_a_repush(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    started, _ = container
    clock, keeper = kept
    restarts_before = started.restarts()
    await resolve(keeper.push("a", PushedApp(text="A")))
    await resolve(keeper.push("b", PushedApp(text="B")))

    await resolve(clock.device.reboot())
    await resolve(
        clock.device.wait_until_online(
            timeout=LIMIT, interval=_INTERVAL, wait_for_offline=_WAIT_FOR_OFFLINE
        )
    )
    started.wait_for_restart(restarts_before)
    lost = await _pushed_names(clock)
    result = await resolve(keeper.repush())

    assert lost == []
    assert result.pushed == 2
    assert await _pushed_names(clock) == ["a", "b"]


async def test_only_the_missing_apps_are_pushed_after_a_restart(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    started, _ = container
    clock, keeper = kept
    restarts_before = started.restarts()
    await resolve(keeper.push("a", PushedApp(text="A")))
    await resolve(keeper.push("b", PushedApp(text="B")))
    await resolve(clock.device.reboot())
    await resolve(
        clock.device.wait_until_online(
            timeout=LIMIT, interval=_INTERVAL, wait_for_offline=_WAIT_FOR_OFFLINE
        )
    )
    started.wait_for_restart(restarts_before)
    # One of the two is there again, pushed by the client, and not by the keeper.
    await resolve(clock.apps.push("b", PushedApp(text="B")))

    result = await resolve(keeper.repush(only_missing=True))

    assert (result.pushed, result.skipped) == (1, 1)
    assert sorted(await _pushed_names(clock)) == ["a", "b"]


async def test_a_held_notification_comes_back_without_a_new_sound(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    clock, keeper = kept
    await resolve(
        keeper.send(
            Notification(text="Door", hold=True, name="door", sound="x", wakeup=True)
        )
    )

    result = await _reboot(keeper)

    assert result.pushed == 1
    # The clock holds it again, which dismissing by its name shows.
    await resolve(keeper.dismiss("door"))
    with pytest.raises(NotFoundError):
        await resolve(clock.notifications.dismiss("door"))


async def test_a_dismissed_notification_does_not_come_back(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    clock, keeper = kept
    await resolve(keeper.send(Notification(text="Door", hold=True, name="door")))
    await resolve(keeper.dismiss("door"))

    result = await _reboot(keeper)

    assert result.pushed == 0
    with pytest.raises(NotFoundError):
        await resolve(clock.notifications.dismiss("door"))


async def test_an_app_whose_lifetime_is_over_is_not_pushed_again(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    clock, keeper = kept
    await resolve(keeper.push("brief", PushedApp(text="B", lifetime_ms=300)))
    await resolve(keeper.push("long", PushedApp(text="L", lifetime_ms=3_600_000)))
    # The memory counts with the monotonic clock, so this is over by then.
    await asyncio.sleep(0.6)

    result = await _reboot(keeper)

    assert (result.pushed, result.expired) == (1, 1)
    assert keeper.names() == ("long",)
    assert await _pushed_names(clock) == ["long"]


async def test_an_app_with_time_left_comes_back(
    container: tuple[FixedPortContainer, str], kept: tuple[_Clock, _Keeper]
) -> None:
    # WRITE: restarts a container of its own.
    clock, keeper = kept
    await resolve(keeper.push("brief", PushedApp(text="B", lifetime_ms=20_000)))

    result = await _reboot(keeper)

    assert result.pushed == 1
    assert await _pushed_names(clock) == ["brief"]
