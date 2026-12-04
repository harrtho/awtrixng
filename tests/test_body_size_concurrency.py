"""Tests that reading the platform for a body cannot make requests block each other."""

import asyncio
import threading
from collections.abc import Callable, Coroutine

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, PayloadTooLargeError
from awtrixng._requests.base import Operation, parse_ok
from awtrixng._requests.limits import SMALL_LIMIT
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.bodies import json_body
from tests.clients import ok_answer

_AsyncHandler = Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]

_CAPABILITIES = "/api/v1/capabilities"
_LARGE = Operation(
    method="POST",
    path="/large",
    json_body=json_body(SMALL_LIMIT + 1),
    parse=parse_ok,
)
_FREE = Operation(method="GET", path="/free", parse=parse_ok)
_CALLERS = 8


class _Gate:
    """A handler that holds back the answer to the capabilities until released."""

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.arrived = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            self.arrived.set()
            await self.release.wait()
            return httpx.Response(200, json=ESP32_CAPABILITIES)
        return ok_answer()


def _client(handler: _AsyncHandler) -> AsyncAwtrixClient:
    return AsyncAwtrixClient("clock.invalid", transport=httpx.MockTransport(handler))


async def _wait_for(event: asyncio.Event) -> None:
    async with asyncio.timeout(1):
        await event.wait()


async def test_other_request_goes_on_once_capabilities_are_read() -> None:
    gate = _Gate()
    async with _client(gate) as client, asyncio.timeout(5):
        large = asyncio.create_task(client._send(_LARGE))
        await _wait_for(gate.arrived)
        other = asyncio.create_task(client._send(_FREE))
        await asyncio.sleep(0.02)
        assert gate.paths == [_CAPABILITIES]

        gate.release.set()
        results = await asyncio.gather(large, other, return_exceptions=True)

    assert isinstance(results[0], PayloadTooLargeError)
    assert results[1] is None
    assert gate.paths == [_CAPABILITIES, "/free"]
    assert not client._lock.locked()


async def test_task_cancelled_while_reading_capabilities_frees_the_client() -> None:
    gate = _Gate()
    async with _client(gate) as client, asyncio.timeout(5):
        large = asyncio.create_task(client._send(_LARGE))
        await _wait_for(gate.arrived)

        large.cancel()
        await asyncio.wait((large,), timeout=1)
        assert large.cancelled()
        gate.release.set()
        await client._send(_FREE)
        # Nothing was cached by the cancelled task, so this one reads again.
        with pytest.raises(PayloadTooLargeError):
            await client._send(_LARGE)

    assert gate.paths == [_CAPABILITIES, "/free", _CAPABILITIES]
    assert not client._lock.locked()


async def test_concurrent_tasks_all_check_their_body() -> None:
    gate = _Gate()
    gate.release.set()
    async with _client(gate) as client, asyncio.timeout(5):
        results = await asyncio.gather(
            *(client._send(_LARGE) for _ in range(_CALLERS)), return_exceptions=True
        )

    assert all(isinstance(result, PayloadTooLargeError) for result in results)
    assert "/large" not in gate.paths
    assert 1 <= gate.paths.count(_CAPABILITIES) <= _CALLERS


def test_concurrent_threads_all_check_their_body() -> None:
    capabilities_reads = 0
    large_requests = 0
    counting = threading.Lock()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal capabilities_reads, large_requests
        with counting:
            if request.url.path == _CAPABILITIES:
                capabilities_reads += 1
            else:
                large_requests += 1
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return ok_answer()

    outcomes: list[object] = []
    client = AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler))

    def send() -> None:
        try:
            outcomes.append(client._send(_LARGE))
        except Exception as error:  # noqa: BLE001 - the test looks at what it was
            outcomes.append(error)

    threads = [threading.Thread(target=send) for _ in range(_CALLERS)]
    with client:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)

    assert not any(thread.is_alive() for thread in threads)
    assert outcomes == [None] * _CALLERS
    assert large_requests == _CALLERS
    assert 1 <= capabilities_reads <= _CALLERS
