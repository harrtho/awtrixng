"""Tests for reading the capabilities of a clock and keeping them."""

import asyncio
import json
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    Capabilities,
    ConnectionFailed,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._requests.base import Operation, parse_ok
from awtrixng._requests.capabilities import CapabilityCache
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_ESP32 = Capabilities.model_validate_json(json.dumps(ESP32_CAPABILITIES))
_TC002 = Capabilities.model_validate_json(json.dumps(TC002_CAPABILITIES))


class _Clock:
    """A handler that gives one answer after the other and keeps the requests."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0)


def _esp32() -> httpx.Response:
    return httpx.Response(200, json=ESP32_CAPABILITIES)


def _tc002() -> httpx.Response:
    return httpx.Response(200, json=TC002_CAPABILITIES)


def test_new_cache_is_empty() -> None:
    assert CapabilityCache().value is None


def test_cache_keeps_an_answer() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)

    assert cache.value is _ESP32


def test_later_answer_replaces_the_cached_one() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)
    cache.keeper()(_TC002)

    assert cache.value is _TC002


def test_dropped_cache_is_empty() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)
    cache.drop()

    assert cache.value is None


def test_answer_to_a_request_from_before_a_drop_is_not_cached() -> None:
    cache = CapabilityCache()
    keep = cache.keeper()
    cache.drop()
    keep(_ESP32)

    assert cache.value is None


def test_answer_to_a_request_from_after_a_drop_is_cached() -> None:
    cache = CapabilityCache()
    cache.drop()
    cache.keeper()(_ESP32)

    assert cache.value is _ESP32


async def test_capabilities_are_read(connect: Connect) -> None:
    handler = _Clock(_tc002())
    clock = connect(handler)

    capabilities = await resolve(clock.client.device.capabilities())

    assert capabilities == _TC002
    (request,) = handler.requests
    assert request.method == "GET"
    # The raw path would also show a query.
    assert request.url.raw_path == _CAPABILITIES.encode()
    assert "Content-Type" not in request.headers
    assert request.read() == b""


async def test_capabilities_are_read_with_the_login(connect: Connect) -> None:
    handler = _Clock(_tc002())
    clock = connect(handler, username="admin", password="pass-word")

    await resolve(clock.client.device.capabilities())

    assert handler.requests[0].headers["Authorization"].startswith("Basic ")


async def test_capabilities_are_read_once(connect: Connect) -> None:
    handler = _Clock(_esp32())
    clock = connect(handler)

    first = await resolve(clock.client.device.capabilities())
    second = await resolve(clock.client.device.capabilities())

    assert first == second == _ESP32
    assert len(handler.requests) == 1


async def test_capabilities_can_be_read_again(connect: Connect) -> None:
    handler = _Clock(_esp32(), _tc002())
    clock = connect(handler)

    await resolve(clock.client.device.capabilities())
    refreshed = await resolve(clock.client.device.capabilities(refresh=True))
    cached = await resolve(clock.client.device.capabilities())

    assert refreshed == cached == _TC002
    assert len(handler.requests) == 2


async def test_first_read_can_ask_for_a_refresh(connect: Connect) -> None:
    handler = _Clock(_esp32())
    clock = connect(handler)

    await resolve(clock.client.device.capabilities(refresh=True))
    await resolve(clock.client.device.capabilities())

    assert len(handler.requests) == 1


async def test_changing_the_result_does_not_change_the_cache(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_esp32()))

    first = await resolve(clock.client.device.capabilities())
    first.platform.id = "changed"
    first.audio.rtttl = False
    assert first.effects is not None
    first.effects.clear()
    second = await resolve(clock.client.device.capabilities())
    second.platform.id = "changed"

    assert await resolve(clock.client.device.capabilities()) == _ESP32


async def test_every_client_has_its_own_cache(connect: Connect) -> None:
    first = connect(_Clock(_esp32()))
    second = connect(_Clock(_tc002()))

    assert await resolve(first.client.device.capabilities()) == _ESP32
    assert await resolve(second.client.device.capabilities()) == _TC002


@pytest.mark.parametrize(
    ("status", "content", "error"),
    [
        (401, b"", AuthenticationError),
        (405, b"", ApiError),
        (200, b"{}", InvalidResponseError),
        (200, b"<html></html>", InvalidResponseError),
    ],
)
async def test_failed_read_caches_nothing(
    connect: Connect, status: int, content: bytes, error: type[Exception]
) -> None:
    handler = _Clock(httpx.Response(status, content=content), _esp32())
    clock = connect(handler)

    with pytest.raises(error):
        await resolve(clock.client.device.capabilities())

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert len(handler.requests) == 2


async def test_failed_refresh_keeps_the_cache(connect: Connect) -> None:
    handler = _Clock(_esp32(), error_answer(500, "internalError"))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ApiError):
        await resolve(clock.client.device.capabilities(refresh=True))

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert len(handler.requests) == 2


async def test_busy_clock_is_asked_for_its_capabilities_again(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _esp32())
    clock = connect(handler)

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert clock.sleeps == [2.0]


# A request after which the clock may offer something else, such as a restart.
_CHANGE = Operation(
    method="POST", path="/change", parse=parse_ok, drops_capabilities=True
)
_OTHER = Operation(method="POST", path="/other", parse=parse_ok)


class _Restarting:
    """A clock that is an ESP32 until it got a request to ``/change``.

    ``outcome`` gives its answer to that request.
    """

    def __init__(self, outcome: Callable[[httpx.Request], httpx.Response]) -> None:
        self.outcome = outcome
        self.capabilities = ESP32_CAPABILITIES
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == "/change":
            self.capabilities = TC002_CAPABILITIES
            return self.outcome(request)
        if request.url.path == "/other":
            return ok_answer()
        return httpx.Response(200, json=self.capabilities)


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=request)


def _disconnect(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("closed", request=request)


def _fail(request: httpx.Request) -> httpx.Response:
    raise RuntimeError("broken")


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (ok_answer, None),
        (lambda request: error_answer(500, "internalError"), ApiError),
        (lambda request: httpx.Response(200, content=b"?"), InvalidResponseError),
        (_time_out, RequestTimeout),
        (_disconnect, ConnectionFailed),
        (_fail, RuntimeError),
    ],
)
async def test_cache_is_dropped_by_a_request_that_changes_the_clock(
    connect: Connect,
    outcome: Callable[[httpx.Request], httpx.Response],
    error: type[Exception] | None,
) -> None:
    handler = _Restarting(outcome)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    expected: AbstractContextManager[object] = (
        nullcontext() if error is None else pytest.raises(error)
    )
    with expected:
        await clock.send(_CHANGE)

    assert await resolve(clock.client.device.capabilities()) == _TC002
    assert handler.paths == [_CAPABILITIES, "/change", _CAPABILITIES]


async def test_other_requests_keep_the_cache(connect: Connect) -> None:
    handler = _Restarting(ok_answer)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await clock.send(_OTHER)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES, "/other"]


async def test_request_that_is_not_sent_keeps_the_cache(connect: Connect) -> None:
    handler = _Restarting(ok_answer)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())
    unsendable = Operation(
        method="POST",
        path="/change",
        parse=parse_ok,
        json_body=float("nan"),
        drops_capabilities=True,
    )

    with pytest.raises(ValueError):
        await clock.send(unsendable)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES]


def test_capabilities_that_one_thread_reads_during_a_change_are_not_cached() -> None:
    paths: list[str] = []
    reading = threading.Event()
    answer = threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/change":
            return ok_answer()
        return httpx.Response(200, json=ESP32_CAPABILITIES)

    with AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        send = client._send

        def send_slowly(operation: Operation[Any]) -> Any:
            result = send(operation)
            if operation.path == _CAPABILITIES and not reading.is_set():
                # The answer is there, but the thread has not cached it yet.
                reading.set()
                assert answer.wait(timeout=5)
            return result

        client._send = send_slowly  # type: ignore[method-assign]
        # A daemon, so that a deadlock fails the test instead of hanging it.
        thread = threading.Thread(target=client.device.capabilities, daemon=True)
        thread.start()
        assert reading.wait(timeout=5)

        client._send(_CHANGE)
        answer.set()
        thread.join(timeout=5)
        client.device.capabilities()

    assert not thread.is_alive()
    assert paths == [_CAPABILITIES, "/change", _CAPABILITIES]


async def test_read_of_a_task_during_a_change_is_not_cached() -> None:
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/change":
            return ok_answer()
        return httpx.Response(200, json=ESP32_CAPABILITIES)

    transport = httpx.MockTransport(handler)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        send = client._send

        async def send_and_change(operation: Operation[Any]) -> Any:
            result = await send(operation)
            if paths == [_CAPABILITIES]:
                # The answer is there, but the task has not cached it yet.
                await send(_CHANGE)
            return result

        client._send = send_and_change  # type: ignore[method-assign]
        await client.device.capabilities()
        await client.device.capabilities()

    assert paths == [_CAPABILITIES, "/change", _CAPABILITIES]


async def test_change_of_a_cancelled_task_drops_the_cache() -> None:
    paths: list[str] = []
    arrived = asyncio.Event()
    release = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/change":
            arrived.set()
            await release.wait()
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=ESP32_CAPABILITIES)
        return ok_answer()

    transport = httpx.MockTransport(handler)
    async with (
        AsyncAwtrixClient("clock.invalid", transport=transport) as client,
        asyncio.timeout(5),
    ):
        await client.device.capabilities()
        task = asyncio.create_task(client._send(_CHANGE))
        await arrived.wait()
        task.cancel()
        await asyncio.wait((task,))
        # The request is still under way, and the cache is still there.
        await client.device.capabilities()
        assert paths == [_CAPABILITIES, "/change"]

        release.set()
        # Waits for the abandoned request to end.
        await client._send(_OTHER)
        await client.device.capabilities()

    assert paths == [_CAPABILITIES, "/change", "/other", _CAPABILITIES]
