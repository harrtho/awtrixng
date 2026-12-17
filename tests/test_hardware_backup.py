"""Tests of what the safe transport does with the backup of the library.

Nothing here opens a socket. A backup reads and writes what the hardware tests must
never touch, so the transport must stop both at the first request that it refuses.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.backup_archives import FULL_FILES, a_backup, a_full_backup
from tests.backup_clock import BackupClock
from tests.hardware.transport import (
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
)


class _Seen(httpx.MockTransport):
    """A made-up clock below the guard that notes what reaches it."""

    def __init__(self) -> None:
        self.clock = BackupClock()
        super().__init__(self.clock)


def _methods(seen: _Seen) -> set[str]:
    return {request.method for request in seen.clock.requests}


@pytest.mark.parametrize("writes", [False, True])
def test_create_backup_stops_at_the_first_refused_read(writes: bool) -> None:
    seen = _Seen()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(seen, writes=writes)
        ) as c,
        pytest.raises(RefusedRequestError),
    ):
        c.maintenance.create_backup(include_secrets=True)

    assert _methods(seen) <= {"GET", "HEAD"}
    assert not [k for k in seen.clock.keys if "system" in k or "secrets" in k]
    assert not [k for k in seen.clock.keys if "oauth" in k]


@pytest.mark.parametrize("writes", [False, True])
async def test_create_backup_stops_at_the_first_refused_read_with_the_async_client(
    writes: bool,
) -> None:
    seen = _Seen()
    inner = httpx.MockTransport(seen.clock)
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError):
            await client.maintenance.create_backup(include_secrets=True)

    assert {r.method for r in seen.clock.requests} <= {"GET", "HEAD"}
    assert not [k for k in seen.clock.keys if "system" in k or "secrets" in k]


class _Watching(httpx.BaseTransport):
    """Sits above the guard and notes each request and whether the guard refused it."""

    def __init__(self, inner: httpx.BaseTransport) -> None:
        self._inner = inner
        self.attempts: list[tuple[str, bool]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        try:
            response = self._inner.handle_request(request)
        except RefusedRequestError:
            self.attempts.append((request.method, True))
            raise
        self.attempts.append((request.method, False))
        return response


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("name", sorted(FULL_FILES))
def test_restore_backup_stops_at_the_first_refused_write(
    writes: bool, name: str
) -> None:
    seen = _Seen()
    watching = _Watching(SafeTransport(seen, writes=writes))
    backup = a_backup({name: FULL_FILES[name]})
    with (
        AwtrixClient("clock.invalid", transport=watching) as client,
        pytest.raises(RefusedRequestError),
    ):
        client.maintenance.restore_backup(backup, confirm=True, system=True)

    # The restore stopped at the refusal: it is the last request that was tried, it
    # is the only one, and every request before it was a read.
    refused = [attempt for attempt in watching.attempts if attempt[1]]
    assert len(refused) == 1
    assert watching.attempts[-1] == refused[0]
    assert all(method in {"GET", "HEAD"} for method, _ in watching.attempts[:-1])
    assert _methods(seen) <= {"GET", "HEAD"}


@pytest.mark.parametrize("writes", [False, True])
async def test_restore_backup_sends_no_write_with_the_async_client(
    writes: bool,
) -> None:
    seen = _Seen()
    inner = httpx.MockTransport(seen.clock)
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError):
            await client.maintenance.restore_backup(
                a_full_backup(), confirm=True, system=True
            )

    assert {r.method for r in seen.clock.requests} <= {"GET", "HEAD"}
