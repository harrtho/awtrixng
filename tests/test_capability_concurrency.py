"""Tests that checking a requirement cannot make requests block each other."""

import asyncio
import threading
import time
from collections.abc import Callable, Coroutine

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, ConnectionFailed
from awtrixng._requests.base import Operation, Requirement, parse_ok
from tests.answers import TC002_CAPABILITIES
from tests.clients import ok_answer

_AsyncHandler = Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]

_CAPABILITIES = "/api/v1/capabilities"
_GUARDED = Operation(
    method="POST",
    path="/guarded",
    parse=parse_ok,
    requires=Requirement("the gamepad", flags=frozenset({"gamepad"})),
)
_FREE = Operation(method="GET", path="/free", parse=parse_ok)
_CALLERS = 8


def _answer(request: httpx.Request) -> httpx.Response:
    if request.url.path == _CAPABILITIES:
        return httpx.Response(200, json=TC002_CAPABILITIES)
    return ok_answer()


class _Gate:
    """A handler that holds back the answer to the capabilities until released.

    It also counts how many requests are in flight at most.
    """

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.arrived = asyncio.Event()
        self.release = asyncio.Event()
        self.in_flight = 0
        self.most_in_flight = 0

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        try:
            if request.url.path == _CAPABILITIES:
                self.arrived.set()
                await self.release.wait()
            else:
                await asyncio.sleep(0)
            return _answer(request)
        finally:
            self.in_flight -= 1


def _client(handler: _AsyncHandler) -> AsyncAwtrixClient:
    transport = httpx.MockTransport(handler)
    return AsyncAwtrixClient("clock.invalid", transport=transport)


def _use_eager_tasks() -> None:
    """Let new tasks start at once, which Python can do since 3.12."""
    factory = getattr(asyncio, "eager_task_factory", None)
    if factory is None:
        pytest.skip("asyncio has no eager tasks")
    asyncio.get_running_loop().set_task_factory(factory)


async def _wait_for(event: asyncio.Event) -> None:
    """Wait for an event, but fail rather than wait for ever."""
    async with asyncio.timeout(1):
        await event.wait()


async def _let_other_tasks_run() -> None:
    # Much longer than a request waits before it starts.
    await asyncio.sleep(0.02)


async def _cancel(task: asyncio.Task[None]) -> None:
    """Cancel a task, which has to stop at once."""
    task.cancel()
    await asyncio.wait((task,), timeout=1)
    assert task.cancelled()


@pytest.mark.parametrize("eager", [False, True])
async def test_concurrent_tasks_can_all_check_a_requirement(eager: bool) -> None:
    if eager:
        _use_eager_tasks()
    gate = _Gate()
    gate.release.set()
    async with _client(gate) as client, asyncio.timeout(5):
        await asyncio.gather(*(client._send(_GUARDED) for _ in range(_CALLERS)))
        reads = gate.paths.count(_CAPABILITIES)
        await client._send(_GUARDED)

    # Each task may read the capabilities, as long as none are cached.
    assert 1 <= reads <= _CALLERS
    assert gate.paths.count(_CAPABILITIES) == reads
    assert gate.paths.count("/guarded") == _CALLERS + 1
    assert gate.most_in_flight == 1


async def test_check_waits_for_the_request_under_way() -> None:
    gate = _Gate()
    async with _client(gate) as client, asyncio.timeout(5):
        first = asyncio.create_task(client._send(_GUARDED))
        await _wait_for(gate.arrived)
        second = asyncio.create_task(client._send(_GUARDED))
        other = asyncio.create_task(client._send(_FREE))
        await _let_other_tasks_run()
        assert gate.paths == [_CAPABILITIES]

        gate.release.set()
        await asyncio.gather(first, second, other)

    assert gate.paths.count("/guarded") == 2
    assert gate.most_in_flight == 1


@pytest.mark.parametrize("eager", [False, True])
async def test_task_cancelled_while_reading_capabilities_frees_the_client(
    eager: bool,
) -> None:
    if eager:
        _use_eager_tasks()
    gate = _Gate()
    async with _client(gate) as client, asyncio.timeout(5):
        first = asyncio.create_task(client._send(_GUARDED))
        await _wait_for(gate.arrived)
        second = asyncio.create_task(client._send(_GUARDED))

        await _cancel(first)
        await _let_other_tasks_run()

        # The read is still under way, so the next one waits.
        assert gate.paths == [_CAPABILITIES]
        gate.release.set()
        await second
        await client._send(_FREE)

    # The cancelled task sent nothing else, and cached nothing.
    assert gate.paths == [_CAPABILITIES, _CAPABILITIES, "/guarded", "/free"]
    assert not client._lock.locked()


# Between and during the read of the capabilities and the request itself.
@pytest.mark.parametrize("pause", [0, 0.0005, 0.001, 0.0015, 0.002, 0.003, 0.01])
@pytest.mark.parametrize("steps", range(6))
async def test_task_cancelled_at_any_time_frees_the_client(
    pause: float, steps: int
) -> None:
    gate = _Gate()
    gate.release.set()
    async with _client(gate) as client, asyncio.timeout(5):
        tasks = [asyncio.create_task(client._send(_GUARDED)) for _ in range(3)]
        await asyncio.sleep(pause)
        for _ in range(steps):
            await asyncio.sleep(0)
        tasks[0].cancel()
        tasks[1].cancel()
        await asyncio.wait(tasks)
        await client._send(_GUARDED)

    assert tasks[2].exception() is None
    assert gate.most_in_flight == 1
    assert not client._lock.locked()


async def test_timeout_of_the_caller_while_reading_capabilities() -> None:
    gate = _Gate()

    async def expire_during_the_read(timeout: asyncio.Timeout) -> None:
        await gate.arrived.wait()
        timeout.reschedule(asyncio.get_running_loop().time())

    async with _client(gate) as client, asyncio.timeout(5):
        with pytest.raises(TimeoutError):
            # Without a deadline until the read is known to be under way.
            async with asyncio.timeout(None) as timeout:
                expiry = asyncio.create_task(expire_during_the_read(timeout))
                await client._send(_GUARDED)
        await expiry
        gate.release.set()
        await client._send(_GUARDED)

    assert gate.paths == [_CAPABILITIES, _CAPABILITIES, "/guarded"]


async def test_closing_while_reading_capabilities_ends_all_tasks() -> None:
    gate = _Gate()
    client = _client(gate)
    first = asyncio.create_task(client._send(_GUARDED))
    await _wait_for(gate.arrived)
    second = asyncio.create_task(client._send(_GUARDED))
    await _let_other_tasks_run()

    async with asyncio.timeout(1):
        await client.aclose()
        results = await asyncio.gather(first, second, return_exceptions=True)

    assert [type(result) for result in results] == [ConnectionFailed, RuntimeError]
    assert gate.paths == [_CAPABILITIES]
    assert not client._lock.locked()


def test_concurrent_threads_can_all_check_a_requirement() -> None:
    paths: list[str] = []
    in_flight: list[int] = []
    active = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active
        active += 1
        in_flight.append(active)
        paths.append(request.url.path)
        # Long enough for other threads to run into the request.
        time.sleep(0.001)
        active -= 1
        return _answer(request)

    client = AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler))
    results: list[None] = []
    threads = [
        # A daemon, so that a deadlock fails the test instead of hanging it.
        threading.Thread(
            target=lambda: results.append(client._send(_GUARDED)), daemon=True
        )
        for _ in range(_CALLERS)
    ]
    with client:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)

        assert not any(thread.is_alive() for thread in threads)

    assert len(results) == _CALLERS
    assert 1 <= paths.count(_CAPABILITIES) <= _CALLERS
    assert paths.count("/guarded") == _CALLERS
    assert max(in_flight) == 1
