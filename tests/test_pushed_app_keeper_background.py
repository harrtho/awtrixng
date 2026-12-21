"""Tests that a keeper starts nothing in the background, and is safe to share."""

import asyncio
import threading

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AsyncPushedAppKeeper,
    AwtrixClient,
    PushedApp,
    PushedAppKeeper,
    RepushResult,
)
from tests.clients import AsyncDriver, Connect, SyncDriver, ok_answer, resolve
from tests.keeper_clock import PUSHED, Clock, keeper_of


async def test_a_keeper_starts_no_thread_and_no_task(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    threads = set(threading.enumerate())
    tasks = asyncio.all_tasks()

    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A")))
    await resolve(keeper.push_many("b", [PushedApp(text="B")]))
    await resolve(keeper.delete("a"))
    await resolve(keeper.repush())
    keeper.forget("b")
    keeper.clear()

    assert set(threading.enumerate()) == threads
    assert asyncio.all_tasks() == tasks


async def test_the_clock_sees_only_the_calls_that_were_made(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)

    await resolve(keeper.push("a", PushedApp(text="A")))
    first = len(clock.requests)
    await asyncio.sleep(0.05)

    assert first == 1
    assert len(clock.requests) == first


async def test_the_threads_of_one_keeper_keep_the_order_of_the_requests(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    if not isinstance(driver, SyncDriver):
        pytest.skip("threads use the keeper of the synchronous client")
    keeper = PushedAppKeeper(driver.client)
    start = threading.Barrier(8)
    names = [f"app{index}" for index in range(8)]

    def work(name: str) -> None:
        start.wait()
        for turn in range(5):
            keeper.push(name, PushedApp(text=f"{name}-{turn}"))

    threads = [threading.Thread(target=work, args=(name,)) for name in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not any(thread.is_alive() for thread in threads)
    assert sorted(keeper.names()) == sorted(names)
    first_seen = list(dict.fromkeys(clock.pushed_names()))
    assert list(keeper.names()) == first_seen
    clock.forget()
    keeper.repush()
    assert [body["text"] for _, body in clock.pushed()] == [
        f"{name}-4" for name in keeper.names()
    ]


async def test_the_tasks_of_one_keeper_keep_the_order_of_the_requests(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    if not isinstance(driver, AsyncDriver):
        pytest.skip("tasks use the keeper of the asynchronous client")
    keeper = AsyncPushedAppKeeper(driver.client)

    async def work(name: str) -> None:
        for turn in range(5):
            await keeper.push(name, PushedApp(text=f"{name}-{turn}"))

    await asyncio.gather(*(work(f"app{index}") for index in range(8)))

    assert list(keeper.names()) == list(dict.fromkeys(clock.pushed_names()))
    assert len(keeper.names()) == 8


async def test_a_cancelled_push_remembers_nothing_and_frees_the_lock() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    block = True
    seen: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if block:
            started.set()
            await release.wait()
        return ok_answer(request)

    async with AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        keeper = AsyncPushedAppKeeper(client)
        task = asyncio.create_task(keeper.push("a", PushedApp(text="A")))
        await asyncio.wait_for(started.wait(), timeout=5)

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert keeper.names() == ()
        # The client finishes the request that it already started, in its own task.
        release.set()
        block = False
        await asyncio.wait_for(keeper.push("b", PushedApp(text="B")), timeout=5)
        assert keeper.names() == ("b",)
        assert len(seen) == 2


async def test_a_second_thread_waits_for_the_request_of_the_first() -> None:
    entered = threading.Event()
    release = threading.Event()
    first = True
    pushed: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal first
        pushed.append(request.url.path.removeprefix(PUSHED))
        if first:
            first = False
            entered.set()
            assert release.wait(timeout=10)
        return ok_answer(request)

    with AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        keeper = PushedAppKeeper(client)
        results: list[RepushResult] = []
        slow = threading.Thread(
            target=keeper.push, args=("x", PushedApp(text="X")), daemon=True
        )
        later = threading.Thread(
            target=lambda: results.append(keeper.repush()), daemon=True
        )
        slow.start()
        assert entered.wait(timeout=10)
        later.start()
        later.join(timeout=0.3)

        # The push again waits for the push, which it needs to see to send it.
        assert later.is_alive()
        assert keeper.names() == ()

        release.set()
        slow.join(timeout=10)
        later.join(timeout=10)

        assert not slow.is_alive()
        assert not later.is_alive()
        assert [r.pushed for r in results] == [1]
        assert pushed == ["x", "x"]
