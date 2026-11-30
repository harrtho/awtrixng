"""Tests for what only the asynchronous client does."""

import asyncio
import gc
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from functools import partial
from typing import Any

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, ConnectionFailed, aio
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import error_answer, ok_answer

_AsyncHandler = Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]
# A way to call a function that sends a request.
_Caller = Callable[[Callable[[], Awaitable[None]]], Coroutine[None, None, None]]

_OPERATION = Operation(method="GET", path="/api/v1/device", parse=parse_ok)
_FIRST = Operation(method="GET", path="/first", parse=parse_ok)
_SECOND = Operation(method="GET", path="/second", parse=parse_ok)
# The local clock does not answer this one.
_SILENT = Operation(method="GET", path="/silent", parse=parse_ok)
_OK = b'HTTP/1.1 200 OK\r\nContent-Length: 11\r\n\r\n{"ok":true}'
_CLOSED = "cannot send a request, the client has been closed"


def _client(handler: _AsyncHandler, **options: Any) -> AsyncAwtrixClient:
    transport = httpx.MockTransport(handler)
    return AsyncAwtrixClient("clock.invalid", transport=transport, **options)


class _Gate:
    """A handler that holds back the answer to ``/first`` until released."""

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.answered: list[str] = []
        self.first_arrived = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == "/first":
            self.first_arrived.set()
            await self.release.wait()
        self.answered.append(request.url.path)
        return ok_answer()


async def _answer(request: httpx.Request) -> httpx.Response:
    return ok_answer()


async def _let_other_tasks_run() -> None:
    # Much longer than a request waits before it starts.
    await asyncio.sleep(0.02)


async def _wait_for(event: asyncio.Event) -> None:
    """Wait for an event, but fail rather than wait for ever."""
    async with asyncio.timeout(1):
        await event.wait()


def _use_eager_tasks() -> None:
    """Let new tasks start at once, which Python can do since 3.12."""
    factory = getattr(asyncio, "eager_task_factory", None)
    if factory is None:
        pytest.skip("asyncio has no eager tasks")
    asyncio.get_running_loop().set_task_factory(factory)


async def _send_within_a_second(
    client: AsyncAwtrixClient, operation: Operation[None]
) -> None:
    async with asyncio.timeout(1):
        await client._send(operation)


async def _cancel(task: asyncio.Task[Any]) -> None:
    """Cancel a task, which has to stop at once."""
    task.cancel()
    await asyncio.wait((task,), timeout=1)
    assert task.cancelled()


@pytest.fixture
async def reports() -> list[dict[str, Any]]:
    """Return what asyncio reports from now on, such as an error nobody saw."""
    collected: list[dict[str, Any]] = []
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda loop, context: collected.append(context))
    return collected


@pytest.fixture
async def local_clock() -> AsyncIterator[str]:
    """Serve a clock on a real socket and return its host."""
    writers: list[asyncio.StreamWriter] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writers.append(writer)
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                if not head.startswith(b"GET /silent "):
                    writer.write(_OK)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    yield f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
    server.close()
    for writer in writers:
        writer.close()
    await server.wait_closed()


def _pool(client: AsyncAwtrixClient) -> Any:
    """Return the connection pool of httpcore, which has no public name."""
    transport: Any = client._http._transport
    return transport._pool


async def test_leaving_the_context_closes_the_client() -> None:
    async with _client(_answer) as client:
        assert not client._http.is_closed

    assert client._http.is_closed


async def test_context_closes_the_client_after_an_error() -> None:
    client = _client(_answer)

    with pytest.raises(KeyError):
        async with client:
            raise KeyError

    assert client._http.is_closed


async def test_only_one_request_is_in_flight() -> None:
    gate = _Gate()
    async with _client(gate) as client:
        first = asyncio.create_task(client._send(_FIRST))
        await _wait_for(gate.first_arrived)
        second = asyncio.create_task(client._send(_SECOND))
        await _let_other_tasks_run()
        # The second request has to wait for the first one.
        assert gate.paths == ["/first"]
        gate.release.set()
        async with asyncio.timeout(1):
            await asyncio.gather(first, second)

    assert gate.paths == ["/first", "/second"]


async def test_failed_request_lets_the_next_task_send() -> None:
    calls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        raise httpx.ConnectError("refused", request=request)

    async with _client(handler) as client, asyncio.timeout(1):
        errors = await asyncio.gather(
            client._send(_OPERATION),
            client._send(_OPERATION),
            return_exceptions=True,
        )

    assert [type(error) for error in errors] == [ConnectionFailed] * 2
    assert len(calls) == 2


async def test_other_requests_are_sent_while_waiting_to_retry() -> None:
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if paths == ["/first"]:
            return error_answer(503, "serviceBusy")
        return ok_answer()

    async with _client(handler) as client:

        async def sleep(delay: float) -> None:
            await _send_within_a_second(client, _SECOND)

        client._sleep = sleep
        await _send_within_a_second(client, _FIRST)

    assert paths == ["/first", "/second", "/first"]


async def test_cancelled_caller_stops_at_once_and_its_request_goes_on() -> None:
    gate = _Gate()
    async with _client(gate) as client:
        first = asyncio.create_task(client._send(_FIRST))
        await _wait_for(gate.first_arrived)
        second = asyncio.create_task(client._send(_SECOND))

        await _cancel(first)
        await _let_other_tasks_run()

        # The request is still under way, so the next one waits.
        assert gate.paths == ["/first"]
        assert gate.answered == []
        gate.release.set()
        async with asyncio.timeout(1):
            await second
        await _send_within_a_second(client, _OPERATION)

    assert gate.answered == ["/first", "/second", "/api/v1/device"]


async def test_cancelling_a_waiting_task_does_not_affect_the_others() -> None:
    gate = _Gate()
    async with _client(gate) as client:
        first = asyncio.create_task(client._send(_FIRST))
        await _wait_for(gate.first_arrived)
        second = asyncio.create_task(client._send(_SECOND))
        await _let_other_tasks_run()

        await _cancel(second)
        third = asyncio.create_task(client._send(_OPERATION))
        await _let_other_tasks_run()

        # The first request is still in flight, so the third one waits.
        assert gate.paths == ["/first"]
        gate.release.set()
        async with asyncio.timeout(1):
            await asyncio.gather(first, third)

    assert gate.paths == ["/first", "/api/v1/device"]


# Before, while and after the second request waits to start.
@pytest.mark.parametrize("pause", [0, 0.0005, 0.001, 0.002, 0.01])
@pytest.mark.parametrize("steps", range(5))
async def test_task_cancelled_when_its_turn_comes_frees_the_client(
    pause: float, steps: int
) -> None:
    gate = _Gate()
    async with _client(gate) as client:
        first = asyncio.create_task(client._send(_FIRST))
        await _wait_for(gate.first_arrived)
        second = asyncio.create_task(client._send(_SECOND))
        await _let_other_tasks_run()

        gate.release.set()
        await asyncio.sleep(pause)
        for _ in range(steps):
            await asyncio.sleep(0)
        second.cancel()
        await asyncio.wait((first, second), timeout=1)
        await _send_within_a_second(client, _OPERATION)

    assert gate.paths in (
        ["/first", "/api/v1/device"],
        ["/first", "/second", "/api/v1/device"],
    )


async def test_cancelling_while_waiting_to_retry_leaves_the_client_usable() -> None:
    waiting = asyncio.Event()
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/first":
            return error_answer(503, "serviceBusy")
        return ok_answer()

    async def sleep(delay: float) -> None:
        waiting.set()
        await asyncio.Event().wait()

    async with _client(handler) as client:
        client._sleep = sleep
        task = asyncio.create_task(client._send(_FIRST))
        await _wait_for(waiting)

        await _cancel(task)
        await _send_within_a_second(client, _SECOND)

    assert paths == ["/first", "/second"]


async def test_timeout_of_the_caller_leaves_the_client_usable() -> None:
    gate = _Gate()
    async with _client(gate) as client:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01):
                await client._send(_FIRST)
        gate.release.set()

        await _send_within_a_second(client, _SECOND)


def _work_without_yielding() -> None:
    # The event loop cannot act in this time.
    time.sleep(0.01)


async def _call_with_a_timeout_of_zero(send: Callable[[], Awaitable[None]]) -> None:
    async with asyncio.timeout(0):
        await send()


async def _call_after_the_deadline(send: Callable[[], Awaitable[None]]) -> None:
    async with asyncio.timeout(0.005):
        _work_without_yielding()
        await send()


async def _call_after_cancelling_itself(
    send: Callable[[], Awaitable[None]],
) -> None:
    task = asyncio.current_task()
    assert task is not None
    task.cancel()
    await send()


async def _call_in_wait_for_after_the_deadline(
    send: Callable[[], Awaitable[None]],
) -> None:
    async def work() -> None:
        _work_without_yielding()
        await send()

    # Before Python 3.12, wait_for takes several steps to cancel.
    await asyncio.wait_for(work(), 0.005)


@pytest.mark.parametrize("eager", [False, True])
@pytest.mark.parametrize(
    "caller",
    [
        _call_with_a_timeout_of_zero,
        _call_after_the_deadline,
        _call_after_cancelling_itself,
        _call_in_wait_for_after_the_deadline,
    ],
)
async def test_cancellation_that_is_due_sends_nothing(
    caller: _Caller, eager: bool
) -> None:
    if eager:
        _use_eager_tasks()
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return ok_answer()

    operation = Operation(method="POST", path="/first", parse=parse_ok)
    async with _client(handler) as client:
        task = asyncio.create_task(caller(partial(client._send, operation)))
        await asyncio.wait((task,), timeout=1)

        assert task.done()
        assert task.cancelled() or isinstance(task.exception(), TimeoutError)
        await _let_other_tasks_run()
        assert paths == []
        assert not client._lock.locked()
        await _send_within_a_second(client, _SECOND)

    assert paths == ["/second"]


@pytest.mark.parametrize("eager", [False, True])
async def test_closing_before_the_request_starts_sends_nothing(eager: bool) -> None:
    if eager:
        _use_eager_tasks()
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return ok_answer()

    client = _client(handler)
    task = asyncio.create_task(client._send(_FIRST))
    # The task now has its turn, but its request has not started.
    await asyncio.sleep(0)
    assert client._lock.locked()

    await client.aclose()
    await asyncio.wait((task,), timeout=1)

    assert str(task.exception()) == _CLOSED
    assert paths == []
    assert not client._lock.locked()


async def test_waiting_to_retry_does_not_block_the_event_loop() -> None:
    answers = [error_answer(503, "serviceBusy", {"Retry-After": "0"})]

    async def handler(request: httpx.Request) -> httpx.Response:
        return answers.pop() if answers else ok_answer()

    # With the real sleep of asyncio.
    async with _client(handler) as client:
        await _send_within_a_second(client, _OPERATION)

    assert answers == []


@pytest.mark.parametrize(
    "error", [httpx.ConnectError("refused"), RuntimeError("broken")]
)
async def test_error_after_the_caller_is_gone_is_not_reported(
    reports: list[dict[str, Any]], error: Exception
) -> None:
    arrived = asyncio.Event()
    release = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/first":
            arrived.set()
            await release.wait()
            raise error
        return ok_answer()

    async with _client(handler) as client:
        task = asyncio.create_task(client._send(_FIRST))
        await _wait_for(arrived)
        await _cancel(task)
        release.set()
        await _send_within_a_second(client, _SECOND)
    # asyncio reports an unseen error when its task is collected.
    del task
    gc.collect()

    assert reports == []


async def test_request_of_a_forgotten_client_is_kept_until_it_ends(
    reports: list[dict[str, Any]],
) -> None:
    arrived = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        arrived.set()
        # Only the task of the request refers to this future.
        await asyncio.get_running_loop().create_future()
        return ok_answer()

    task = asyncio.create_task(_client(handler)._send(_FIRST))
    await _wait_for(arrived)
    await _cancel(task)
    del task
    gc.collect()

    assert reports == []
    (request,) = aio._RUNNING_REQUESTS
    await _cancel(request)
    assert aio._RUNNING_REQUESTS == set()


async def test_closing_aborts_the_request_of_a_cancelled_task(
    reports: list[dict[str, Any]],
) -> None:
    gate = _Gate()
    client = _client(gate)
    task = asyncio.create_task(client._send(_FIRST))
    await _wait_for(gate.first_arrived)
    await _cancel(task)

    async with asyncio.timeout(1):
        await client.aclose()

    assert client._http.is_closed
    assert not client._lock.locked()
    assert aio._RUNNING_REQUESTS == set()
    assert gate.answered == []
    del task
    gc.collect()
    assert reports == []


@pytest.mark.parametrize("eager", [False, True])
async def test_closing_ends_all_tasks_that_use_the_client(eager: bool) -> None:
    if eager:
        _use_eager_tasks()
    gate = _Gate()
    client = _client(gate)
    first = asyncio.create_task(client._send(_FIRST))
    await _wait_for(gate.first_arrived)
    second = asyncio.create_task(client._send(_SECOND))
    await _let_other_tasks_run()

    async with asyncio.timeout(1):
        await client.aclose()
        results = await asyncio.gather(first, second, return_exceptions=True)

    assert [type(result) for result in results] == [ConnectionFailed, RuntimeError]
    assert str(results[0]) == "GET /first was aborted before it was answered"
    assert str(results[1]) == _CLOSED
    assert gate.paths == ["/first"]
    assert not client._lock.locked()


async def test_cancelled_closing_still_closes_the_client() -> None:
    arrived = asyncio.Event()
    stopping = asyncio.Event()
    stop = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        arrived.set()
        try:
            await asyncio.Event().wait()
        finally:
            # Take a while to stop, so that closing has to wait.
            stopping.set()
            await stop.wait()
        return ok_answer()

    client = _client(handler)
    task = asyncio.create_task(client._send(_FIRST))
    # A handler that is never released would keep the event loop from ending.
    try:
        await _wait_for(arrived)
        closing = asyncio.create_task(client.aclose())
        await _wait_for(stopping)

        await _cancel(closing)

        assert client._http.is_closed
    finally:
        stop.set()
    await asyncio.wait((task,), timeout=1)
    assert isinstance(task.exception(), ConnectionFailed)


async def test_timeout_around_the_context_does_not_wait_for_the_request() -> None:
    gate = _Gate()
    loop = asyncio.get_running_loop()
    start = loop.time()

    # Should closing wait for the request, the outer timeout ends the test.
    async with asyncio.timeout(5):
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01):
                async with _client(gate) as client:
                    await client._send(_FIRST)

    assert loop.time() - start < 2
    assert client._http.is_closed


def test_closing_the_event_loop_aborts_the_request_of_a_cancelled_task() -> None:
    reports: list[dict[str, Any]] = []

    async def run() -> AsyncAwtrixClient:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda loop, context: reports.append(context))
        gate = _Gate()
        client = _client(gate)
        task = asyncio.create_task(client._send(_FIRST))
        await _wait_for(gate.first_arrived)
        await _cancel(task)
        # The client is not closed, and the request is still under way.
        return client

    client = asyncio.run(run())
    gc.collect()

    assert reports == []
    assert not client._lock.locked()
    assert aio._RUNNING_REQUESTS == set()


async def test_cancelled_requests_leave_the_connection_pool_clean(
    local_clock: str,
) -> None:
    # A short timeout, so that an exhausted pool fails the test quickly.
    async with AsyncAwtrixClient(local_clock, timeout=1) as client:
        pool = _pool(client)
        async with asyncio.timeout(20):
            for number in range(200):
                task = asyncio.create_task(client._send(_OPERATION))
                # Until the request has reached the pool of httpcore.
                while not pool._requests and not task.done():
                    await asyncio.sleep(0)
                # Cancel after each number of steps that it goes through then.
                for _ in range(number % 40):
                    await asyncio.sleep(0)
                task.cancel()
                await asyncio.wait((task,))
                assert task.cancelled() or task.exception() is None
                # Waits until an abandoned request has ended.
                await client._send(_OPERATION)

        # What the pool of httpcore loses stays in these lists.
        assert pool._requests == []
        assert [connection.is_idle() for connection in pool.connections] == [True]


async def test_closing_ends_a_request_to_a_silent_clock(local_clock: str) -> None:
    client = AsyncAwtrixClient(local_clock)
    await _send_within_a_second(client, _OPERATION)
    task = asyncio.create_task(client._send(_SILENT))
    await asyncio.sleep(0.05)
    await _cancel(task)
    assert client._lock.locked()

    async with asyncio.timeout(1):
        await client.aclose()

    assert not client._lock.locked()
    assert _pool(client).connections == []
