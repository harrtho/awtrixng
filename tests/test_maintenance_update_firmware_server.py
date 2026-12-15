"""Tests that both clients confirm a firmware update from a server on a real socket.

The server behaves as an ESP32 does by the upstream description: it reads the
whole upload, drops the connection without an answer, and then answers with the
new version after it was gone for a moment. Nothing here was seen on a hardware
clock.
"""

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    FirmwareUpdateError,
    FirmwareUpdateResult,
)

_NAME = "firmware-awtrix-ng.bin"
# A text that is no real value, and that no other value of a test holds.
_MARK = "SERVERMARK-5521-ec"
_IMAGE = b"\x7fIMG" + _MARK.encode() + b"\x00" * (3 << 20)


@dataclass
class _Server:
    """Where the server listens, what it was asked for and what it does."""

    host: str = ""
    paths: list[str] = field(default_factory=list)
    uploaded: int = 0
    # The number of reads after the upload that are dropped without an answer.
    dropped_reads: int = 2
    new_version: str = "1.3.0"


def _body(version: str, uptime: int) -> dict[str, Any]:
    return {
        "version": version,
        "uid": "u",
        "uptimeSeconds": uptime,
        "updateImage": _NAME,
    }


@pytest.fixture
def server() -> Iterator[_Server]:
    """Serve a clock that restarts into a new firmware, in a thread of its own."""
    seen = _Server()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.paths.append(self.path)
            if seen.uploaded and seen.dropped_reads:
                seen.dropped_reads -= 1
                self.close_connection = True
                return
            version = seen.new_version if seen.uploaded else "1.2.0"
            self._answer(200, _body(version, 3 if seen.uploaded else 500))

        def do_POST(self) -> None:
            seen.paths.append(self.path)
            length = int(self.headers["Content-Length"])
            received = self.rfile.read(length)
            assert _MARK.encode() in received
            seen.uploaded += 1
            # Taken, and gone without an answer.
            self.close_connection = True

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
        thread = threading.Thread(target=httpd.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield seen
        finally:
            httpd.shutdown()
            thread.join()


def test_a_dropped_connection_after_the_upload_is_confirmed_by_the_new_version(
    server: _Server,
) -> None:
    with AwtrixClient(server.host) as clock:
        result = clock.maintenance.update_firmware(
            _IMAGE, confirm=True, interval=0.05, timeout=20
        )

    assert result == FirmwareUpdateResult("1.2.0", "1.3.0")
    assert server.uploaded == 1
    assert server.paths == ["/api/v1/device", "/update"] + ["/api/v1/device"] * 3


async def test_a_dropped_connection_is_confirmed_with_the_async_client(
    server: _Server,
) -> None:
    async with AsyncAwtrixClient(server.host) as clock:
        result = await clock.maintenance.update_firmware(
            _IMAGE, confirm=True, interval=0.05, timeout=20
        )

    assert result == FirmwareUpdateResult("1.2.0", "1.3.0")
    assert server.uploaded == 1
    assert server.paths == ["/api/v1/device", "/update"] + ["/api/v1/device"] * 3


def test_a_clock_that_comes_back_with_the_same_version_is_confirmed_by_its_uptime(
    server: _Server,
) -> None:
    server.new_version = "1.2.0"
    # Its uptime of 3 is lower than the 500 of before.
    with AwtrixClient(server.host) as clock:
        result = clock.maintenance.update_firmware(
            _IMAGE, confirm=True, interval=0.05, timeout=20
        )

    assert result == FirmwareUpdateResult("1.2.0", "1.2.0")


def test_a_clock_that_never_answers_again_is_not_confirmed(server: _Server) -> None:
    server.dropped_reads = 10**6
    with (
        AwtrixClient(server.host) as clock,
        pytest.raises(FirmwareUpdateError) as caught,
    ):
        clock.maintenance.update_firmware(
            _IMAGE, confirm=True, interval=0.05, timeout=1
        )

    assert caught.value.reason == "not_confirmed"
    assert caught.value.version is None
    assert caught.value.__cause__ is not None
    assert server.uploaded == 1
