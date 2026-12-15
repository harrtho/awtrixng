"""How large a request body may be. Nothing here does I/O, so both clients use it.

The sizes are the ones that the firmware documents. Whether a clock keeps to
them has been checked only for awtrix-linux, see ``docs/platforms.md``.
awtrix-linux took bodies above them.
"""

from enum import Enum
from typing import Final

from awtrixng._requests.base import BodyLimit
from awtrixng.exceptions import PayloadTooLargeError

# What the ESP32 platforms take as a body, in bytes.
SMALL_LIMIT: Final = 8192
# What this client sends at most as a body, in bytes (2 MiB), to every platform
# but the ones in _UNCAPPED_PLATFORMS. It is the size that the documentation
# gives for the largest clock.
LARGE_LIMIT: Final = 2 * 1024 * 1024
# The platforms that refuse a body above SMALL_LIMIT. Others, also ones that are
# not known yet, are left to decide for themselves.
_SMALL_PLATFORMS: Final = frozenset({"esp32", "esp32s3"})
# The platforms to which a body above LARGE_LIMIT is sent, as it was seen that
# they take one: the clock answers 413 itself if it takes no more. Only
# awtrix-linux was probed, so every other platform keeps the cap.
_UNCAPPED_PLATFORMS: Final = frozenset({"linux"})


class SizeCheck(Enum):
    """What the size of a body means for a request."""

    SEND = "SEND"
    REFUSE = "REFUSE"
    # The size is above SMALL_LIMIT, so the platform of the clock decides.
    ASK_PLATFORM = "ASK_PLATFORM"


def check_size(policy: BodyLimit | int, size: int) -> SizeCheck:
    """Return what to do with a body of ``size`` bytes under a policy."""
    if policy is BodyLimit.NONE:
        return SizeCheck.SEND
    if isinstance(policy, int):
        return SizeCheck.SEND if size <= policy else SizeCheck.REFUSE
    if size <= SMALL_LIMIT:
        return SizeCheck.SEND
    return SizeCheck.ASK_PLATFORM


def takes_body(platform: str | None, size: int) -> bool:
    """Return whether a body above SMALL_LIMIT is sent to a platform.

    ``platform`` is ``None`` if the platform could not be read. It is then not
    known to take a body above LARGE_LIMIT, so such a body is not sent.
    """
    if platform in _SMALL_PLATFORMS:
        return False
    return size <= LARGE_LIMIT or platform in _UNCAPPED_PLATFORMS


def payload_too_large(
    policy: BodyLimit | int, size: int, platform: str | None = None
) -> PayloadTooLargeError:
    """Return the error for a body that is not sent.

    The message has sizes only, as the body can hold secrets.
    """
    if isinstance(policy, int):
        reason = f"more than the {policy} bytes that this request takes"
    elif platform in _SMALL_PLATFORMS:
        reason = f"more than the {SMALL_LIMIT} bytes that platform {platform} takes"
    elif platform is not None:
        reason = f"more than the {LARGE_LIMIT} bytes that platform {platform} takes"
    else:
        reason = f"more than the {LARGE_LIMIT} bytes that this client sends"
    return PayloadTooLargeError(
        413,
        "payloadTooLarge",
        f"the request body has {size} bytes, {reason}; it was not sent",
    )
