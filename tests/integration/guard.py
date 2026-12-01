"""Keeps the integration tests away from real clocks.

The tests may change the clock that they talk to, so they only run against
``awtrix-linux`` without a board.
"""

from ipaddress import ip_address
from typing import Final

import httpx

from awtrixng import AwtrixClient
from awtrixng._transport import base_url

# Set to 1 to let the tests use a program on another computer.
ALLOW_REMOTE: Final = "AWTRIX_LINUX_ALLOW_REMOTE"


class RefusedTargetError(Exception):
    """The integration tests must not run against this address."""


def _is_this_computer(url: str) -> bool:
    # Read as the clients read it, so that the host that is checked is the one
    # that they connect to.
    host = httpx.URL(base_url(url)).host
    if host.lower() == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        # Another name, which can stand for any address.
        return False


def check_target(
    url: str, *, allow_remote: bool, transport: httpx.BaseTransport | None = None
) -> None:
    """Raise ``RefusedTargetError`` unless the tests may run against a URL.

    The host must be ``localhost`` or a loopback address, unless
    ``allow_remote`` is true. This is checked before anything is sent. Then the
    capabilities are read, and the platform must be ``linux``. ``transport``
    replaces the network transport of the client.
    """
    if not allow_remote and not _is_this_computer(url):
        raise RefusedTargetError(
            "AWTRIX_LINUX_URL does not point at this computer. "
            f"Set {ALLOW_REMOTE} to 1 to allow that."
        )
    with AwtrixClient(url, transport=transport) as clock:
        platform = clock.device.capabilities().platform.id
    if platform != "linux":
        raise RefusedTargetError(
            f"the platform at AWTRIX_LINUX_URL is {platform!r}, not 'linux'"
        )
