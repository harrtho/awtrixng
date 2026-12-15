"""The rules of confirming a firmware update, apart from any network access.

The clients upload the image, ask the clock for its state and sleep. This module
checks the arguments, keeps the deadline and tells from each state that the
clock reports whether the update is confirmed, has failed or is still unknown.
It is given the time of ``time.monotonic`` and never reads a clock itself.

The state before the upload is the reference. The update is confirmed when the
clock reports another version, or an uptime that is lower than before, which is
what a restart into the same version shows. It has failed when the clock reports
the update state ``failed``. A ``failed`` that was already there before the
upload is stale and does not count until something shows that it is new: the
clock reported another state or went away after the upload, or its release or
error text differs from the one before.
"""

import logging
from typing import Final

import httpx

from awtrixng._transport import _check_timeout
from awtrixng._waiting import ATTEMPT_TIMEOUT, TOLERATED
from awtrixng.exceptions import (
    AwtrixError,
    ConnectionFailed,
    FirmwareUpdateError,
    InvalidResponseError,
    PayloadTooLargeError,
    RequestTimeout,
)
from awtrixng.models.firmware import FirmwareUpdateResult
from awtrixng.models.state import DeviceState

_LOGGER: Final = logging.getLogger("awtrixng")

# What asking for the state may fail with while the clock installs the update
# and restarts. Everything else, such as a wrong password, ends the wait with
# that error.
TOLERATED_POLLING: Final = (*TOLERATED, InvalidResponseError)

# What shows that the clock was gone.
_GONE: Final = (ConnectionFailed, RequestTimeout)
# What shows that no connection was made, so that nothing of the upload arrived.
_NOT_CONNECTED: Final = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

# The name that a firmware is sent under if the clock names none and the caller
# gives none. It is the clock that decides what it takes.
DEFAULT_NAME: Final = "firmware.bin"
# The platform whose image is limited, and the limit by the upstream description.
LIMITED_PLATFORM: Final = "tc002"
IMAGE_LIMIT: Final = 8 * 1024 * 1024
_FAILED: Final = "failed"

# What observing a state can give: the confirmed update, the error to raise, or
# nothing yet.
Verdict = FirmwareUpdateResult | FirmwareUpdateError | None


def check_arguments(*, timeout: float, interval: float) -> None:
    """Raise ``TypeError`` or ``ValueError`` for an argument that cannot be used.

    Both follow the rule for the timeouts of the client. The messages name the
    argument and never show its value.
    """
    _check_timeout("timeout", timeout)
    _check_timeout("interval", interval)


def firmware_name(name: str | None, update_image: str | None) -> str:
    """Return the name that a firmware is sent under.

    ``name`` is the name that the caller gave or the name of the file, or
    ``None``. ``update_image`` is what the clock names as the file that it takes.
    A clock that names none, such as awtrix-linux, takes any name. Otherwise the
    name must be the one of the clock, and ``ValueError`` is raised for any other
    name. The message never holds a name, as it can be part of a path.
    """
    if not update_image:
        return DEFAULT_NAME if name is None else name
    if name is None or name == update_image:
        return update_image
    raise ValueError("the file name is not the updateImage that the clock names")


def check_image_size(size: int, platform: str | None) -> None:
    """Raise ``PayloadTooLargeError`` for an image that the platform cannot take.

    Only a ``tc002`` limits it, by the upstream description. Nothing is checked
    for another platform, or if the platform is not known. The message has sizes
    only.
    """
    if platform == LIMITED_PLATFORM and size > IMAGE_LIMIT:
        raise PayloadTooLargeError(
            413,
            "payloadTooLarge",
            f"the image has {size} bytes, more than the {IMAGE_LIMIT} bytes "
            f"that platform {platform} takes; it was not sent",
        )


def may_have_started(error: AwtrixError) -> bool:
    """Tell whether an upload that failed with ``error`` may have reached the clock.

    A connection that could not be made, or timed out while it was made or
    while waiting for a free connection, took nothing. Anything else can have
    come after the first bytes were written, also a write that failed at its
    first bytes, which cannot be told from a later one, and an error whose cause
    is not known is taken for that as well.
    """
    return not isinstance(error.__cause__, _NOT_CONNECTED)


class Confirmation:
    """The state of the confirmation of one firmware update.

    ``before`` is the state that was read before the upload, and ``now`` a time
    of ``time.monotonic`` at the end of the upload, from which ``timeout``
    counts.
    """

    def __init__(
        self, before: DeviceState, *, timeout: float, interval: float, now: float
    ) -> None:
        self._previous_version = before.version
        self._previous_uptime = before.uptime_seconds
        update = before.update
        self._previous_state = None if update is None else update.state
        self._previous_release = None if update is None else update.release
        self._previous_error = None if update is None else update.error
        self._timeout = timeout
        self._interval = interval
        self._deadline = now + timeout
        # Whether a state of "failed" can be taken for the result of this upload.
        self._fresh = self._previous_state != _FAILED
        self._attempts = 0
        self._last_error: Exception | None = None
        self._last_version: str | None = None
        self._last_update_error: str | None = None

    def attempt_timeout(self, client_timeout: float, now: float) -> float | None:
        """Return the timeout for the next attempt, or None if time is up."""
        left = self._deadline - now
        if left <= 0:
            return None
        return min(client_timeout, ATTEMPT_TIMEOUT, left)

    def failed(self, error: Exception) -> None:
        """Note an attempt that failed with an error that is tolerated.

        The error becomes the cause of the error that ends the wait. A clock
        that was gone makes a state of ``failed`` count that came before.
        """
        self._attempts += 1
        self._last_error = error
        if isinstance(error, _GONE):
            self._fresh = True
        _LOGGER.debug(
            "confirming the firmware update: attempt %d failed (%s)",
            self._attempts,
            type(error).__name__,
        )

    def observe(self, state: DeviceState) -> Verdict:
        """Note a state of the clock, and say what it shows.

        The result is a ``FirmwareUpdateResult`` for a confirmed update, a
        ``FirmwareUpdateError`` to be raised for a failed one, and ``None`` if
        nothing is known yet.
        """
        self._attempts += 1
        update = state.update
        update_state = None if update is None else update.state
        release = None if update is None else update.release
        update_error = None if update is None else update.error
        self._last_version = state.version
        self._last_update_error = update_error
        if update_state != _FAILED or self._is_new(release, update_error):
            self._fresh = True
        if update_state == _FAILED and self._fresh:
            return self._error("failed", state.version, update_error)
        if self._is_changed(state):
            return FirmwareUpdateResult(self._previous_version, state.version)
        return None

    def pause(self, now: float) -> float | None:
        """Return the seconds to sleep before the next attempt, None if time is up."""
        left = self._deadline - now
        if left <= 0:
            return None
        return min(self._interval, left)

    def expired(self) -> FirmwareUpdateError:
        """Return the error for a confirmation that ran out of time."""
        return self._error("not_confirmed", self._last_version, self._last_update_error)

    def _error(
        self, reason: str, version: str | None, update_error: str | None
    ) -> FirmwareUpdateError:
        error = FirmwareUpdateError(
            reason, self._previous_version, version, update_error
        )
        error.__cause__ = self._last_error
        return error

    def _is_new(self, release: str | None, error: str | None) -> bool:
        return release != self._previous_release or error != self._previous_error

    def _is_changed(self, state: DeviceState) -> bool:
        if state.version != self._previous_version:
            return True
        uptime = state.uptime_seconds
        previous = self._previous_uptime
        return uptime is not None and previous is not None and uptime < previous
