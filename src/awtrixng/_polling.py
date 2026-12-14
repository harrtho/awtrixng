"""The rules of asking a clock again until it has finished, apart from any network.

Some requests start work on the clock and answer at once that the work is going
on, such as a scan for Wi-Fi networks. The result is read by asking again. The
clients send the requests and sleep. This module checks the arguments, keeps the
deadline and tells how long one attempt may take and how long to pause. It is
given the time of ``time.monotonic`` and never reads a clock itself.
"""

import logging
from typing import Final

from awtrixng._transport import _check_timeout
from awtrixng.exceptions import RequestTimeout

_LOGGER: Final = logging.getLogger("awtrixng")

# The longest that one attempt may take, in seconds. A clock that is busy can
# accept a connection and then not answer, which must not use up the time.
ATTEMPT_TIMEOUT: Final = 5.0


def check_arguments(*, timeout: float, interval: float) -> None:
    """Raise ``TypeError`` or ``ValueError`` for an argument that cannot be used.

    Both follow the rule for the timeouts of the client. The messages name the
    argument and never show its value.
    """
    _check_timeout("timeout", timeout)
    _check_timeout("interval", interval)


class Polling:
    """The state of one run of asking again. ``now`` is a time of ``time.monotonic``.

    ``what`` names the work in the error for a run that ran out of time, such as
    ``"the Wi-Fi scan"``, and ``pending`` says what the clock answered while it
    was going on, such as ``"scanning"``.
    """

    def __init__(
        self,
        *,
        timeout: float,
        interval: float,
        now: float,
        what: str,
        pending: str,
    ) -> None:
        self._timeout = timeout
        self._interval = interval
        self._deadline = now + timeout
        self._what = what
        self._pending = pending
        self._attempts = 0
        self._last_error: Exception | None = None
        self._last_was_pending = False

    def attempt_timeout(self, client_timeout: float, now: float) -> float | None:
        """Return the timeout for the next attempt, or None if time is up."""
        left = self._deadline - now
        if left <= 0:
            return None
        return min(client_timeout, ATTEMPT_TIMEOUT, left)

    def still_working(self) -> None:
        """Note an answer that says that the work is going on."""
        self._attempts += 1
        # An error that was put up with earlier says nothing about this answer.
        self._last_error = None
        self._last_was_pending = True
        _LOGGER.debug("polling: attempt %d, the clock is still working", self._attempts)

    def failed(self, error: Exception) -> None:
        """Note an attempt that failed with an error that does not end the run."""
        self._attempts += 1
        self._last_error = error
        self._last_was_pending = False
        _LOGGER.debug(
            "polling: attempt %d failed (%s)", self._attempts, type(error).__name__
        )

    def pause(self, now: float) -> float | None:
        """Return the seconds to sleep before the next attempt.

        None means that time is up, or that it would be up when the pause ends:
        no attempt could follow, so the run ends without sleeping.
        """
        left = self._deadline - now
        if self._interval >= left:
            return None
        return self._interval

    def expired(self) -> RequestTimeout:
        """Return the error for a run that ran out of time.

        The last error that was put up with is its cause, unless a later attempt
        got the answer that the work was going on. Then there is no cause, and the
        message says what the clock answered.
        """
        message = f"{self._what} did not finish within {self._timeout:g} seconds"
        if self._last_was_pending:
            message += f": the clock kept answering that it was {self._pending}"
        error = RequestTimeout(message)
        error.__cause__ = self._last_error
        return error
