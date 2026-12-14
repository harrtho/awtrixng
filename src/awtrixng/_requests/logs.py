"""Requests for the log of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.logs import LogPage

_PATH: Final = "/api/v1/logs"
# The clock reads the number as an unsigned 32 bit integer.
_LARGEST_AFTER: Final = 2**32 - 1


def _check_after(after: int) -> None:
    if isinstance(after, bool) or not isinstance(after, int):
        raise ValueError(  # noqa: TRY004
            f"after must be an int, not {type(after).__name__}"
        )
    if not 0 <= after <= _LARGEST_AFTER:
        raise ValueError(f"after must be from 0 to {_LARGEST_AFTER}")


def get_logs(after: int = 0, timeout: float | None = None) -> Operation[LogPage]:
    """Read the lines of the log that are newer than ``after``, once.

    The request is a ``GET`` without a body. There is no query for 0, which asks
    for every line that the clock holds, and ``after=<n>`` for any other number.
    The clock reads ``after`` as an unsigned 32 bit integer and takes any text
    for a number, a negative number for a huge one and text that is no number
    for 0, so the number is checked here: ``ValueError`` is raised, with a message
    that shows no value, for a ``bool``, a ``float``, text, ``None``, a negative
    number and one above 4294967295. The answer is read as a ``LogPage``, whose
    lines are private. ``timeout`` is used instead of the timeout of the client,
    in seconds. The request needs no capability of the clock and drops none.
    """
    _check_after(after)
    return Operation(
        method="GET",
        path=_PATH,
        query={"after": str(after)} if after else {},
        parse=model_parser(LogPage),
        timeout=timeout,
    )
