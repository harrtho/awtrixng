"""A clock that opens the session of a phone, for the tests of ``gamepad.remote``.

The clock is a mock transport that answers the session with a port that the test
names, and ends it. Nothing here opens a socket.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from tests.answers import LINUX_CAPABILITIES
from tests.clients import Driver, SyncDriver

REMOTE = "/api/v1/gamepad/remote"
CAPABILITIES = "/api/v1/capabilities"
TOKEN = "00112233445566778899aabbccddeeff"
FLAG = {**LINUX_CAPABILITIES, "gamepadRemote": True}


class PhoneClock:
    """A clock that opens a session on a port and ends it, and notes the requests."""

    def __init__(
        self,
        port: int,
        *,
        session: int = 9,
        end: httpx.Response | None = None,
        start: httpx.Response | None = None,
        capabilities: dict[str, Any] = FLAG,
    ) -> None:
        self.port = port
        self.session = session
        self.end = end
        self.start = start
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []
        self.on_end: list[Any] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        if request.method == "POST":
            if self.start is not None:
                return self.start
            return httpx.Response(
                200,
                json={
                    "port": self.port,
                    "token": TOKEN,
                    "player": 2,
                    "session": self.session,
                },
            )
        for note in self.on_end:
            note()
        return (
            self.end if self.end is not None else httpx.Response(200, json={"ok": True})
        )

    @property
    def sent(self) -> list[tuple[str, str]]:
        return [
            (r.method, r.url.path) for r in self.requests if r.url.path != CAPABILITIES
        ]


@asynccontextmanager
async def enter_session(
    clock: Driver, *arguments: Any, **keywords: Any
) -> AsyncIterator[Any]:
    """Enter ``gamepad.remote`` of either client, with ``with`` or ``async with``."""
    if isinstance(clock, SyncDriver):
        with clock.client.gamepad.remote(*arguments, **keywords) as phone:
            yield phone
    else:
        async with clock.client.gamepad.remote(*arguments, **keywords) as phone:
            yield phone
