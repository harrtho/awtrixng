"""Tests for what the safe transport does with ``system.configure_wifi``.

The method sends a ``PUT`` to the system and then a reboot, and the transport
refuses both. Nothing here opens a socket.
"""

from typing import Any

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.hardware.transport import (
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
)

_MARK = "MARKER-7731-xq"
_SYSTEM_REASON = "the configuration of the system is never read or changed"


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Fails the test if it is used."""

    def __init__(self) -> None:
        self.calls = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("reboot", [False, True])
def test_no_wifi_setup_reaches_the_transport_below(writes: bool, reboot: bool) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_SYSTEM_REASON) as error,
    ):
        client.system.configure_wifi(
            "net-a", f"{_MARK}-wifi", hostname=f"{_MARK}-host", reboot=reboot
        )

    assert inner.calls == 0
    for shown in (str(error.value), repr(error.value)):
        _shows_nothing(shown)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("reboot", [False, True])
async def test_no_wifi_setup_reaches_the_transport_below_with_the_async_client(
    writes: bool, reboot: bool
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_SYSTEM_REASON) as error:
            await client.system.configure_wifi(
                "net-a", f"{_MARK}-wifi", hostname=f"{_MARK}-host", reboot=reboot
            )

    assert inner.calls == 0
    for shown in (str(error.value), repr(error.value)):
        _shows_nothing(shown)


def _shows_nothing(shown: str) -> None:
    assert _MARK not in shown
    assert "/" not in shown
    assert "?" not in shown
    assert "v1" not in shown
    assert "wifi" not in shown.casefold()
    assert "net-a" not in shown


@pytest.mark.parametrize("kind", ["sync", "async"])
async def test_no_restart_is_sent_when_the_put_is_refused(kind: str) -> None:
    # The guard refuses the PUT, so configure_wifi raises before it would send the
    # restart. The requests that the client tried are counted by its own hook.
    sent: list[str] = []
    inner = _NeverCalled()
    if kind == "sync":
        client = AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=True)
        )
        original = client._send

        def send(operation: Any) -> Any:
            sent.append(operation.path)
            return original(operation)

        client._send = send  # type: ignore[method-assign]
        with client, pytest.raises(RefusedRequestError):
            client.system.configure_wifi("net-a", None)
    else:
        async_client = AsyncAwtrixClient(
            "clock.invalid", transport=SafeAsyncTransport(inner, writes=True)
        )
        original_async = async_client._send

        async def send_async(operation: Any) -> Any:
            sent.append(operation.path)
            return await original_async(operation)

        async_client._send = send_async  # type: ignore[method-assign]
        async with async_client:
            with pytest.raises(RefusedRequestError):
                await async_client.system.configure_wifi("net-a", None)

    assert sent == ["/api/v1/system"]
    assert inner.calls == 0
