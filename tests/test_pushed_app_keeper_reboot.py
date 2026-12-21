"""Tests of ``reboot`` of the pushed app keepers, on both clients.

The clock is a script: the answers of ``/version`` say when it goes away and when
it is back, and the client does not sleep for real.
"""

import asyncio
import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AsyncPushedAppKeeper,
    AuthenticationError,
    PushedApp,
    PushedAppKeeper,
    RepushError,
    RepushResult,
    RequestTimeout,
)
from tests.clients import Connect, Driver, ok_answer, resolve
from tests.keeper_clock import (
    PUSHED,
    REBOOT,
    VERSION,
    Keeper,
    Restarting,
    keeper_of,
    lose_the_connection,
    refuse,
)


async def _filled(
    clock: Restarting, connect: Connect, **options: Any
) -> tuple[Driver, Keeper]:
    driver = connect(clock, **options)
    keeper = keeper_of(driver)
    for name in ("c", "a", "b"):
        await resolve(keeper.push(name, PushedApp(text=name.upper())))
    clock.requests.clear()
    clock.log.clear()
    return driver, keeper


async def test_the_clock_is_restarted_waited_for_and_filled_again(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    driver, keeper = await _filled(clock, connect)

    result = await resolve(keeper.reboot(interval=0.1))

    assert result == RepushResult(pushed=3)
    assert clock.log[0] == ("POST", REBOOT)
    versions = [item for item in clock.log if item[1] == VERSION]
    assert len(versions) == 3
    # The apps go only after the last answer of the wait, in the memory order.
    assert clock.after("GET", VERSION) == [("PUT", f"{PUSHED}{name}") for name in "cab"]
    assert clock.pushed() == [
        ("c", {"text": "C"}),
        ("a", {"text": "A"}),
        ("b", {"text": "B"}),
    ]
    assert driver.sleeps


async def test_the_wait_is_the_one_of_the_client_and_never_sleeps_for_real(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    driver, keeper = await _filled(clock, connect)

    await resolve(keeper.reboot(interval=0.25, wait_for_offline=2))

    assert driver.sleeps == [0.25, 0.25]
    assert driver.clock.now == 1000.5


async def test_the_wait_for_offline_is_five_seconds_by_default(
    connect: Connect,
) -> None:
    # The clock keeps answering, so the wait ends when wait_for_offline is over.
    clock = Restarting(Restarting.back())
    driver, keeper = await _filled(clock, connect)

    await resolve(keeper.reboot(interval=1.0))

    assert driver.clock.now == 1005.0
    assert len(clock.pushed()) == 3


def test_the_defaults_and_the_keywords() -> None:
    for keeper in (PushedAppKeeper, AsyncPushedAppKeeper):
        parameters = inspect.signature(keeper.reboot).parameters

        assert list(parameters) == ["self", "timeout", "interval", "wait_for_offline"]
        assert [p.default for p in parameters.values()][1:] == [120.0, 1.0, 5.0]
        assert all(
            p.kind is inspect.Parameter.KEYWORD_ONLY
            for name, p in parameters.items()
            if name != "self"
        )


@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        ({"timeout": 0}, ValueError),
        ({"timeout": -1.0}, ValueError),
        ({"timeout": True}, TypeError),
        ({"interval": 0}, ValueError),
        ({"interval": float("nan")}, ValueError),
        ({"interval": "1"}, TypeError),
        ({"wait_for_offline": -1}, ValueError),
        ({"wait_for_offline": 120}, ValueError),
        ({"timeout": 3.0}, ValueError),
        ({"wait_for_offline": "5"}, TypeError),
        ({"wait_for_offline": True}, TypeError),
    ],
)
async def test_a_wrong_argument_sends_nothing(
    connect: Connect, arguments: dict[str, object], error: type[Exception]
) -> None:
    clock = Restarting()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", PushedApp(text="A")))
    clock.log.clear()

    with pytest.raises(error):
        await resolve(keeper.reboot(**arguments))  # type: ignore[arg-type]

    assert clock.log == []
    assert keeper.names() == ("a",)


async def test_no_argument_is_positional(connect: Connect) -> None:
    clock = Restarting()
    keeper = keeper_of(connect(clock))

    with pytest.raises(TypeError):
        await resolve(keeper.reboot(60.0))  # type: ignore[call-arg]

    assert clock.log == []


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (refuse(500, "boom"), Exception),
        (refuse(401, "unauthorized"), AuthenticationError),
        (lose_the_connection, Exception),
    ],
)
async def test_a_restart_that_fails_pushes_nothing_and_keeps_the_memory(
    connect: Connect, answer: object, error: type[Exception]
) -> None:
    clock = Restarting()
    _, keeper = await _filled(clock, connect, max_retries=0)
    clock.fail[REBOOT] = answer  # type: ignore[assignment]

    with pytest.raises(error):
        await resolve(keeper.reboot())

    assert clock.log == [("POST", REBOOT)]
    assert keeper.names() == ("c", "a", "b")


async def test_a_clock_that_does_not_come_back_keeps_the_memory(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.gone())
    _, keeper = await _filled(clock, connect)

    with pytest.raises(RequestTimeout):
        await resolve(keeper.reboot(timeout=10.0, interval=1.0, wait_for_offline=1))

    assert clock.pushed() == []
    assert keeper.names() == ("c", "a", "b")
    # The clock is back later, and the entries can be pushed again by hand.
    clock.versions[:] = [Restarting.back()]
    result = await resolve(keeper.repush())
    assert result == RepushResult(pushed=3)
    assert clock.pushed_names() == ["c", "a", "b"]


async def test_a_refused_entry_after_the_restart_is_reported(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    _, keeper = await _filled(clock, connect, max_retries=0)
    clock.fail[f"{PUSHED}a"] = refuse(422, "validationFailed")

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.reboot(interval=0.1))

    result = caught.value.result
    assert (result.pushed, result.failed, result.aborted) == (2, 1, False)
    assert result.failed_names == ("a",)
    assert clock.pushed_names() == ["c", "a", "b"]
    assert keeper.names() == ("c", "a", "b")


async def test_a_connection_that_is_lost_while_pushing_again_stops_it(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    _, keeper = await _filled(clock, connect, max_retries=0)
    clock.fail[f"{PUSHED}a"] = lose_the_connection

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.reboot(interval=0.1))

    assert (caught.value.result.pushed, caught.value.result.aborted) == (1, True)
    assert clock.pushed_names() == ["c", "a"]


async def test_the_cached_capabilities_are_dropped(connect: Connect) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    driver, keeper = await _filled(clock, connect)
    await resolve(driver.client.device.capabilities())
    await resolve(driver.client.device.capabilities())
    assert clock.capabilities_reads == 1

    await resolve(keeper.reboot(interval=0.1))
    await resolve(driver.client.device.capabilities())

    assert clock.capabilities_reads == 2


async def test_a_restart_with_nothing_remembered_restarts_and_waits(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    keeper = keeper_of(connect(clock))

    result = await resolve(keeper.reboot(interval=0.1))

    assert result == RepushResult()
    assert clock.log[0] == ("POST", REBOOT)
    assert clock.pushed() == []


async def test_a_restart_by_the_client_is_not_known_to_the_keeper(
    connect: Connect,
) -> None:
    clock = Restarting()
    driver, keeper = await _filled(clock, connect)

    await resolve(driver.client.device.reboot())

    assert clock.log == [("POST", REBOOT)]
    assert keeper.names() == ("c", "a", "b")


async def test_a_cancelled_reboot_keeps_the_memory_and_frees_the_lock() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    block = False

    async def handler(request: httpx.Request) -> httpx.Response:
        if block and request.url.path == REBOOT:
            started.set()
            await release.wait()
        return ok_answer(request)

    async with AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        keeper = AsyncPushedAppKeeper(client)
        await keeper.push("a", PushedApp(text="A"))
        block = True
        task = asyncio.create_task(keeper.reboot())
        await asyncio.wait_for(started.wait(), timeout=5)

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert keeper.names() == ("a",)
        release.set()
        block = False
        await asyncio.wait_for(keeper.push("b", PushedApp(text="B")), timeout=5)
        assert keeper.names() == ("a", "b")
