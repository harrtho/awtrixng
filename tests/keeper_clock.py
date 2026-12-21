"""A stand-in clock for the tests of the pushed app keepers, and the keeper to use."""

import json
from collections.abc import Callable
from typing import Any

import httpx

from awtrixng import AsyncPushedAppKeeper, PushedAppKeeper
from tests.answers import TC002_CAPABILITIES
from tests.clients import AsyncDriver, Driver, error_answer, ok_answer

Keeper = PushedAppKeeper | AsyncPushedAppKeeper

APPS = "/api/v1/apps"
NOTIFICATIONS = "/api/v1/notifications"
PUSHED = "/api/v1/apps/pushed/"
VERSION = "/version"
REBOOT = "/api/v1/device/reboot"
CAPABILITIES = "/api/v1/capabilities"


def keeper_of(driver: Driver) -> Keeper:
    """Return the keeper that fits the client of the driver."""
    if isinstance(driver, AsyncDriver):
        return AsyncPushedAppKeeper(driver.client)
    return PushedAppKeeper(driver.client)


class Clock:
    """A handler that keeps the requests and answers each path as it was told.

    ``fail`` maps a path to a function that makes the answer, or raises what the
    transport raises. Every other request is answered with success.
    """

    def __init__(
        self, fail: dict[str, Callable[[httpx.Request], httpx.Response]] | None = None
    ) -> None:
        self.requests: list[httpx.Request] = []
        self.fail = fail or {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        make = self.fail.get(request.url.path)
        return make(request) if make is not None else ok_answer(request)

    def pushed(self) -> list[tuple[str, Any]]:
        """Return the name and the body of each push, in order."""
        return [
            (request.url.path.removeprefix(PUSHED), json.loads(request.content))
            for request in self.requests
            if request.method == "PUT" and request.url.path.startswith(PUSHED)
        ]

    def notified(self) -> list[Any]:
        """Return the body of each notification that was sent, in order."""
        return [
            json.loads(request.content)
            for request in self.requests
            if request.method == "POST" and request.url.path == NOTIFICATIONS
        ]

    def pushed_names(self) -> list[str]:
        return [name for name, _ in self.pushed()]

    def forget(self) -> None:
        self.requests.clear()


def refuse(
    status: int = 422, code: str = "validationFailed"
) -> Callable[[httpx.Request], httpx.Response]:
    """Return an answer function that refuses the request."""

    def make(request: httpx.Request) -> httpx.Response:
        return error_answer(status, code)

    return make


def lose_the_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


class Restarting(Clock):
    """A clock that is asked to restart, and answers ``/version`` in a script.

    ``versions`` holds what the next requests of ``/version`` get, an answer or an
    error to raise, and the last one stays. ``log`` holds the method and the path
    of every request, in order.
    """

    def __init__(self, *versions: httpx.Response | Exception) -> None:
        super().__init__()
        self.versions = list(versions) or [self.back()]
        self.log: list[tuple[str, str]] = []
        self.capabilities_reads = 0

    @staticmethod
    def back() -> httpx.Response:
        return httpx.Response(
            200, content=b"1.3.0", headers={"Content-Type": "text/plain"}
        )

    @staticmethod
    def gone() -> httpx.ConnectError:
        return httpx.ConnectError("refused")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.log.append((request.method, request.url.path))
        if request.url.path == VERSION:
            self.requests.append(request)
            outcome = (
                self.versions.pop(0) if len(self.versions) > 1 else self.versions[0]
            )
            if isinstance(outcome, Exception):
                raise outcome
            return httpx.Response(
                outcome.status_code, content=outcome.content, headers=outcome.headers
            )
        if request.url.path == CAPABILITIES:
            self.requests.append(request)
            self.capabilities_reads += 1
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return super().__call__(request)

    def after(self, method: str, path: str) -> list[tuple[str, str]]:
        """Return the requests that followed the last one of a method and path."""
        last = max(
            index for index, item in enumerate(self.log) if item == (method, path)
        )
        return self.log[last + 1 :]
