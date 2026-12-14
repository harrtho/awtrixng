"""Requests about the state and the firmware version of the clock."""

from collections.abc import Mapping

from awtrixng._requests.base import Operation, model_parser, parse_ok, parse_text
from awtrixng.models.base import ResponseModel
from awtrixng.models.state import DeviceState


class _Version(ResponseModel):
    version: str


def _parse_version(status: int, headers: Mapping[str, str], content: bytes) -> str:
    return _Version.model_validate_json(content).version


def get_state() -> Operation[DeviceState]:
    """Read the state and the statistics."""
    return Operation(
        method="GET", path="/api/v1/device", parse=model_parser(DeviceState)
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
