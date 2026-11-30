"""Value types shared by several models."""

from datetime import timedelta
from typing import Annotated, TypeAlias

from pydantic import PlainSerializer, PlainValidator

_MILLISECOND = timedelta(milliseconds=1)


def _parse_duration(value: object) -> int:
    if isinstance(value, timedelta):
        milliseconds, rest = divmod(value, _MILLISECOND)
        if rest:
            raise ValueError("a duration must be whole milliseconds")
        return milliseconds
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError("a duration must be int milliseconds or a timedelta")


# A request field for a duration. It accepts milliseconds or a timedelta and
# holds milliseconds. The clock checks the range.
DurationValue: TypeAlias = Annotated[
    int | timedelta,
    PlainValidator(_parse_duration),
    # A list that was changed in place can hold a timedelta.
    PlainSerializer(_parse_duration),
]
