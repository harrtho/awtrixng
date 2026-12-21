"""A stand-in clock for the tests of the pushed app keepers, and the keeper to use."""

import json
from collections.abc import Callable
from typing import Any

import httpx

from awtrixng import AsyncPushedAppKeeper, PushedAppKeeper
from tests.clients import AsyncDriver, Driver, error_answer, ok_answer

Keeper = PushedAppKeeper | AsyncPushedAppKeeper

APPS = "/api/v1/apps"
PUSHED = "/api/v1/apps/pushed/"
VERSION = "/version"
REBOOT = "/api/v1/device/reboot"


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
