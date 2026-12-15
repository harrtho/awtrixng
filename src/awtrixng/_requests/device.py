"""Requests about the state and the firmware version of the clock."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Final

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
    parse_ok,
    parse_text,
)
from awtrixng.models.base import ResponseModel
from awtrixng.models.state import DeviceState
from awtrixng.models.types import DurationValue, _parse_duration

# Deep sleep needs an esp32 or an esp32s3. On a tc002 the route only restarts the
# program (upstream documentation), and awtrix-linux did the same, so a sleep that
# was meant would be a silent restart there. A platform that is not listed is
# let through, as newer firmware may know more.
_DEEP_SLEEP: Final = Requirement(
    "deep sleep", platforms=frozenset({"esp32", "esp32s3"})
)
# The upper bound is a choice of this library, taken from the range of a signed
# 32-bit integer; the firmware limit is not known. awtrix-linux took larger
# values as well.
_LONGEST_SLEEP_MS: Final = 2**31 - 1


class _Version(ResponseModel):
    version: str


def _parse_version(status: int, headers: Mapping[str, str], content: bytes) -> str:
    return _Version.model_validate_json(content).version


def get_state(timeout: float | None = None) -> Operation[DeviceState]:
    """Read the state and the statistics.

    ``timeout`` is used instead of the timeout of the client, in seconds.
    """
    return Operation(
        method="GET",
        path="/api/v1/device",
        parse=model_parser(DeviceState),
        timeout=timeout,
    )


def get_version() -> Operation[str]:
    """Read the firmware version."""
    return Operation(method="GET", path="/api/v1/version", parse=_parse_version)


def get_plain_version(timeout: float | None = None) -> Operation[str]:
    """Read the firmware version from the route that answers with plain text.

    ``timeout`` is used instead of the timeout of the client, in seconds.
    """
    return Operation(method="GET", path="/version", parse=parse_text, timeout=timeout)


def reboot_device() -> Operation[None]:
    """Restart the clock.

    The request has no body and no query. The clock answers before it restarts,
    so the cached capabilities are dropped once the request has been sent,
    whether it succeeds or not. Nothing is required of the clock, as upstream
    describes the route for every platform.
    """
    return Operation(
        method="POST",
        path="/api/v1/device/reboot",
        parse=parse_ok,
        drops_capabilities=True,
    )


def _sleep_milliseconds(duration: DurationValue) -> int:
    """Return a duration as whole milliseconds, or raise ``ValueError``.

    The messages never hold the value.
    """
    if isinstance(duration, timedelta) and duration % timedelta(milliseconds=1):
        raise ValueError("duration must be a timedelta of whole milliseconds")
    try:
        milliseconds = _parse_duration(duration)
    except ValueError:
        raise ValueError(
            "duration must be int milliseconds or a timedelta, not a bool, float "
            "or text"
        ) from None
    if not 1 <= milliseconds <= _LONGEST_SLEEP_MS:
        raise ValueError(f"duration must be from 1 to {_LONGEST_SLEEP_MS} ms")
    return milliseconds


def sleep_device(duration: DurationValue) -> Operation[None]:
    """Put the clock into deep sleep for a duration.

    ``duration`` is ``int`` milliseconds or a ``timedelta`` of whole
    milliseconds, from 1 ms to 2**31 - 1 ms, which is a choice of this library.
    ``ValueError`` is raised for anything else, before anything is sent. The body
    holds ``durationMs`` only. The clock must be an esp32 or an esp32s3, which is
    checked against its capabilities before the request is sent. It answers
    before it sleeps, so the cached capabilities are dropped once the request has
    been sent, whether it succeeds or not.
    """
    return Operation(
        method="POST",
        path="/api/v1/device/sleep",
        json_body={"durationMs": _sleep_milliseconds(duration)},
        parse=parse_ok,
        requires=_DEEP_SLEEP,
        drops_capabilities=True,
    )
