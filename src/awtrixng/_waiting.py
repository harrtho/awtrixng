"""The rules of waiting until a clock answers, apart from any network access.

The clients send the requests and sleep. This module checks the arguments,
keeps the deadline and the phases, and tells what to do after each attempt. It
is given the time of ``time.monotonic`` and never reads a clock itself.

The wait has up to two phases. The first one, which exists only with
``wait_for_offline``, lets a clock that is about to restart go away: it lasts at
most ``wait_for_offline`` seconds, and it ends as soon as an attempt finds the
clock gone, which means that the connection failed or timed out. A busy answer
does not count, as the clock is still there. In the second phase, the first
answer ends the wait. The deadline covers both phases.
"""

import logging
from typing import Final

from awtrixng._transport import _check_timeout
from awtrixng.exceptions import (
    ConnectionFailed,
    InvalidResponseError,
    RequestTimeout,
    UnavailableError,
)

_LOGGER: Final = logging.getLogger("awtrixng")

# The longest that one attempt may take, in seconds. A clock that is starting
# can accept a connection and then not answer, which must not use up the time.
ATTEMPT_TIMEOUT: Final = 5.0


class EmptyVersionError(InvalidResponseError):
    """The clock answered with success, but without a version.

    A clock that is shutting down can do this. It is not a version, so the wait
    goes on.
    """


# What an attempt may fail with while the clock is going away or coming back.
# Everything else, such as a wrong password, ends the wait with that error.
TOLERATED: Final = (
    ConnectionFailed,
    RequestTimeout,
    UnavailableError,
    EmptyVersionError,
)

# What shows that the clock is gone.
_GONE: Final = (ConnectionFailed, RequestTimeout)


def check_arguments(
    *, timeout: float, interval: float, wait_for_offline: float
) -> None:
    """Raise ``TypeError`` or ``ValueError`` for an argument that cannot be used.

    ``timeout`` and ``interval`` follow the rule for the timeouts of the client.
    ``wait_for_offline`` may also be 0, and must be less than ``timeout``.
    """
    _check_timeout("timeout", timeout)
    _check_timeout("interval", interval)
    if isinstance(wait_for_offline, bool) or not isinstance(
        wait_for_offline, int | float
    ):
        raise TypeError("wait_for_offline must be a number of seconds")
    # NaN fails every comparison.
    if not 0 <= wait_for_offline < timeout:
        raise ValueError("wait_for_offline must be 0 or more and less than timeout")


class Waiting:
    """The state of one wait. ``now`` is always a time of ``time.monotonic``."""

    def __init__(
        self, *, timeout: float, interval: float, wait_for_offline: float, now: float
    ) -> None:
        self._timeout = timeout
        self._interval = interval
        self._deadline = now + timeout
        self._offline_until = now + wait_for_offline
        self._awaiting_offline = wait_for_offline > 0
        self._attempts = 0
        self._last_error: Exception | None = None

    def attempt_timeout(self, client_timeout: float, now: float) -> float | None:
        """Return the timeout for the next attempt, or None if time is up."""
        left = self._deadline - now
        if left <= 0:
            return None
        return min(client_timeout, ATTEMPT_TIMEOUT, left)

    def answered(self, now: float) -> bool:
        """Note an answer. Return whether the wait is over."""
        self._attempts += 1
        self._end_first_phase_when_due(now)
        return not self._awaiting_offline

    def failed(self, error: Exception) -> None:
        """Note an attempt that failed with an error from ``TOLERATED``."""
        self._attempts += 1
        self._last_error = error
        _LOGGER.debug(
            "waiting for the clock: attempt %d failed (%s)",
            self._attempts,
            type(error).__name__,
        )
        if isinstance(error, _GONE):
            self._awaiting_offline = False

    def pause(self, now: float) -> float | None:
        """Return the seconds to sleep before the next attempt, None if time is up."""
        left = self._deadline - now
        if left <= 0:
            return None
        self._end_first_phase_when_due(now)
        pause = min(self._interval, left)
        if self._awaiting_offline:
            pause = min(pause, self._offline_until - now)
        return pause

    def expired(self) -> RequestTimeout:
        """Return the error for a wait that ran out of time."""
        error = RequestTimeout(
            f"the clock did not come online within {self._timeout:g} seconds"
        )
        error.__cause__ = self._last_error
        return error

    def _end_first_phase_when_due(self, now: float) -> None:
        if now >= self._offline_until:
            self._awaiting_offline = False
