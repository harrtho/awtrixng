"""The rules of following the log of a clock, apart from any network.

The clock keeps its newest log lines in a ring and numbers them. A page of the
log holds ``next``, the number of the newest line, and the lines that are newer
than the number that was asked for, consecutive and ending at ``next``. The
numbers start at 0 with the program, so a restart of the clock takes them back.

The clients send the requests and sleep. This module tells which lines are new,
what to ask for next, and when a lost connection has lasted too long. It is
given the time of ``time.monotonic`` and never reads a clock itself.

The follower remembers the number of the newest line that it gave out and the
last few lines. The next request asks for the lines after the first of those,
so that every page overlaps what was given out. The overlap shows a restart
that numbers the lines higher than before, which the numbers alone would take
for new lines.
"""

import logging
from collections import deque
from collections.abc import Sequence
from typing import Final

from awtrixng._transport import _check_timeout
from awtrixng.exceptions import (
    ConnectionFailed,
    RequestTimeout,
    UnavailableError,
)

_LOGGER: Final = logging.getLogger("awtrixng")

# The longest that one attempt may take, in seconds. A clock that is busy can
# accept a connection and then not answer, which must not use up the time.
ATTEMPT_TIMEOUT: Final = 5.0

# How many of the last lines are asked for again with every request.
OVERLAP: Final = 8

# What an attempt may fail with while the clock is away or busy. Everything else
# ends the following with that error.
TOLERATED: Final = (ConnectionFailed, RequestTimeout, UnavailableError)


def check_arguments(
    *, interval: float, reconnect_timeout: float | None, history: bool
) -> None:
    """Raise ``TypeError`` or ``ValueError`` for an argument that cannot be used.

    ``interval`` and ``reconnect_timeout`` follow the rule for the timeouts of
    the client, and ``reconnect_timeout`` may also be ``None``. ``history`` must
    be a ``bool``. The messages name the argument and never show its value.
    """
    _check_timeout("interval", interval)
    if reconnect_timeout is not None:
        _check_timeout("reconnect_timeout", reconnect_timeout)
    if not isinstance(history, bool):
        raise TypeError("history must be a bool")


class LogFollower:
    """What has been given out of the log, and what to give out of the next page.

    ``history`` says whether the lines that the first answer holds are given out
    (``True``) or only the lines that come after it (``False``).
    """

    def __init__(self, *, history: bool) -> None:
        self._history = history
        self._started = False
        self._resync = False
        # The number of the newest line that was seen, 0 if there is none.
        self._position = 0
        # The last lines that were seen, the last of which has number _position.
        self._tail: deque[str] = deque(maxlen=OVERLAP)

    @property
    def after(self) -> int:
        """Return the number to ask the clock for lines after."""
        if self._resync:
            return 0
        return self._position - len(self._tail)

    @property
    def resyncing(self) -> bool:
        """Return whether the next request starts again, and needs no pause."""
        return self._resync

    def accept(self, newest: int, lines: Sequence[str]) -> list[str]:
        """Take the answer to a request for ``after`` and return the new lines.

        ``newest`` is ``next`` of the page, and ``lines`` are the lines after
        ``after``, which end at ``newest``. If the lines that were seen are not
        in the page, ``resyncing`` is true afterwards and nothing is returned:
        the clock has started again, and the next request, for all lines,
        gives the new ones.
        """
        if self._resync:
            return self._take_all(newest, lines)
        if not self._started:
            self._started = True
            new = list(lines) if self._history else []
            self._remember(newest, lines)
            return new
        if self._position == 0:
            # Nothing was seen, so everything in the page is new.
            return self._take_all(newest, lines)
        if newest < self._position or not lines:
            # The numbers went back, or the page ends before the lines that were
            # seen. Both mean that the clock started again.
            _LOGGER.debug("following the log: the numbering went back")
            self._resync = True
            return []
        first = newest - len(lines) + 1
        seen = self._position - first + 1
        if seen <= 0:
            # None of the lines that were seen is left in the clock.
            return self._take_all(newest, lines)
        if list(lines[:seen]) != list(self._tail)[-seen:]:
            # The numbers fit, but the lines are not the ones that were seen.
            _LOGGER.debug("following the log: the lines do not match")
            self._resync = True
            return []
        new = list(lines[seen:])
        self._tail.extend(new)
        self._position = newest
        return new

    def _take_all(self, newest: int, lines: Sequence[str]) -> list[str]:
        self._resync = False
        self._remember(newest, lines)
        return list(lines)

    def _remember(self, newest: int, lines: Sequence[str]) -> None:
        self._position = newest
        self._tail.clear()
        self._tail.extend(lines)


class Outage:
    """How long the clock has been away, in the time of ``time.monotonic``.

    The outage starts with the first failure of a series and ends with the next
    answer. ``reconnect_timeout`` is its longest length in seconds, or ``None``
    for no limit.
    """

    def __init__(self, reconnect_timeout: float | None) -> None:
        self._timeout = reconnect_timeout
        self._deadline: float | None = None
        self._last_error: Exception | None = None

    def attempt_timeout(self, client_timeout: float, now: float) -> float | None:
        """Return the timeout for the next attempt, or None if time is up."""
        if self._deadline is None:
            return min(client_timeout, ATTEMPT_TIMEOUT)
        left = self._deadline - now
        if left <= 0:
            return None
        return min(client_timeout, ATTEMPT_TIMEOUT, left)

    def failed(self, error: Exception, now: float) -> None:
        """Note an attempt that failed with an error that does not end the run."""
        if self._deadline is None and self._timeout is not None:
            self._deadline = now + self._timeout
        self._last_error = error
        _LOGGER.debug(
            "following the log: the attempt failed (%s)", type(error).__name__
        )

    def answered(self) -> None:
        """Note an answer, which ends the outage."""
        self._deadline = None
        self._last_error = None

    def pause(self, interval: float, now: float) -> float | None:
        """Return the seconds to sleep before the next attempt.

        None means that time is up, or that it would be up when the pause ends:
        no attempt could follow, so the run ends without sleeping.
        """
        if self._deadline is not None and interval >= self._deadline - now:
            return None
        return interval

    def expired(self) -> RequestTimeout:
        """Return the error for an outage that lasted too long.

        The last error is its cause. The message shows no value of the log.
        """
        error = RequestTimeout(
            f"the clock could not be reached for {self._timeout:g} seconds"
        )
        error.__cause__ = self._last_error
        return error
