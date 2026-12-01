"""Tests that both clients read the state from a server on a real socket."""

import base64
import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from awtrixng import AsyncAwtrixClient, AuthenticationError, AwtrixClient
from tests.answers import ESP32_STATE

_USERNAME = "admin"
_PASSWORD = "pass word: ü"
_AUTHORIZATION = (
    f"Basic {base64.b64encode(f'{_USERNAME}:{_PASSWORD}'.encode()).decode()}"
)
# No login and a wrong password.
_WRONG_LOGINS = [(None, None), (_USERNAME, "wrong")]


@dataclass
class _Server:
    """Where the server listens and which paths it was asked for."""

    host: str
    paths: list[str] = field(default_factory=list)


@pytest.fixture
def server() -> Iterator[_Server]:
    """Serve the state of a clock with a login, in a thread of its own."""
    seen = _Server(host="")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.paths.append(self.path)
            if self.headers.get("Authorization") != _AUTHORIZATION:
                self._answer(401, {"error": {"code": "unauthorized"}})
            elif self.path == "/api/v1/device":
                self._answer(200, ESP32_STATE)
            else:
                self._answer(404, {"error": {"code": "notFound"}})

        def _answer(self, status: int, answer: dict[str, Any]) -> None:
            body = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Keep the requests out of the output of the tests."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        seen.host = f"127.0.0.1:{httpd.server_address[1]}"
        # A short interval, so that the server stops quickly.
        thread = threading.Thread(target=httpd.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield seen
        finally:
            httpd.shutdown()
            thread.join()


def test_state_is_read(server: _Server) -> None:
    with AwtrixClient(server.host, username=_USERNAME, password=_PASSWORD) as clock:
        state = clock.device.state()

    assert (state.uid, state.current_app) == ("0000deadbeef", "Date")
    assert server.paths == ["/api/v1/device"]


async def test_state_is_read_with_the_async_client(server: _Server) -> None:
    async with AsyncAwtrixClient(
        server.host, username=_USERNAME, password=_PASSWORD
    ) as clock:
        state = await clock.device.state()

    assert (state.uid, state.current_app) == ("0000deadbeef", "Date")
    assert server.paths == ["/api/v1/device"]


@pytest.mark.parametrize(("username", "password"), _WRONG_LOGINS)
def test_state_needs_the_login(
    server: _Server, username: str | None, password: str | None
) -> None:
    with (
        AwtrixClient(server.host, username=username, password=password) as clock,
        pytest.raises(AuthenticationError),
    ):
        clock.device.state()


@pytest.mark.parametrize(("username", "password"), _WRONG_LOGINS)
async def test_state_needs_the_login_with_the_async_client(
    server: _Server, username: str | None, password: str | None
) -> None:
    async with AsyncAwtrixClient(
        server.host, username=username, password=password
    ) as clock:
        with pytest.raises(AuthenticationError):
            await clock.device.state()
