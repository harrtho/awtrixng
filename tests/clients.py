"""Both clients behind one interface, so that a test can check them alike."""

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeVar, cast

import httpx

from awtrixng import AsyncAwtrixClient, AwtrixClient
from awtrixng._requests.base import Operation

_T = TypeVar("_T")

# What stands in for the clock. It answers a request or raises an error.
Handler = Callable[[httpx.Request], httpx.Response]


def ok_answer(request: httpx.Request | None = None) -> httpx.Response:
    """Return the usual answer of a clock to a request that changes something."""
    return httpx.Response(200, json={"ok": True})


def error_answer(
    status: int, code: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    """Return an error answer of a clock."""
    body = {"error": {"code": code, "message": "reason", "field": "name"}}
    return httpx.Response(status, json=body, headers=headers)


async def resolve(result: _T | Awaitable[_T]) -> _T:
    """Return what a method of either client returns, awaiting it if needed."""
    if inspect.isawaitable(result):
        return await cast("Awaitable[_T]", result)
    return result


class SyncDriver:
    """An ``AwtrixClient``, used like the asynchronous one.

    It does not wait between retries, but notes the times in ``sleeps``.
    """

    def __init__(self, handler: Handler, host: str, **options: Any) -> None:
        transport = httpx.MockTransport(handler)
        self.client = AwtrixClient(host, transport=transport, **options)
        self.sleeps: list[float] = []
        self.client._sleep = self.sleeps.append

    async def send(self, operation: Operation[_T]) -> _T:
        return self.client._send(operation)

    async def close(self) -> None:
        self.client.close()


class AsyncDriver:
    """An ``AsyncAwtrixClient``.

    It does not wait between retries, but notes the times in ``sleeps``.
    """

    def __init__(self, handler: Handler, host: str, **options: Any) -> None:
        transport = httpx.MockTransport(handler)
        self.client = AsyncAwtrixClient(host, transport=transport, **options)
        self.sleeps: list[float] = []
        self.client._sleep = self._sleep

    async def _sleep(self, delay: float) -> None:
        self.sleeps.append(delay)

    async def send(self, operation: Operation[_T]) -> _T:
        return await self.client._send(operation)

    async def close(self) -> None:
        await self.client.aclose()


Driver = SyncDriver | AsyncDriver


class Connect(Protocol):
    """The ``connect`` fixture, which creates the client under test."""

    def __call__(
        self, handler: Handler = ..., host: str = ..., **options: Any
    ) -> Driver: ...
