"""A page of the log of the clock."""

from collections.abc import Iterator
from typing import Any, Final

from pydantic import Field, StrictInt, StrictStr, model_validator

from awtrixng.models.base import ResponseModel

# The number of a line is an unsigned 32 bit integer on the clock.
_UINT32_MAX: Final = 2**32 - 1


class LogPage(ResponseModel):
    """A page of the log, as ``device.logs`` reads it.

    The clock numbers its log lines from 1 when its program starts, and keeps
    only the newest ones in a ring buffer. By the upstream description the
    buffer is 34 times 81 bytes, so the number of lines depends on their
    length; awtrix-linux held 42 lines in one run. ``next`` is the number of the
    newest line, and 0 if there is none. ``lines`` are the lines that were asked
    for, the ones numbered above the ``after`` of the request, up to and including
    ``next``. They are consecutive, so the number of the first is ``first``. The
    list is empty when there is nothing newer, and then ``next`` is the newest
    number all the same. The numbers start again at 0 when the clock restarts, so
    a ``next`` that is lower than an earlier one means a restart.

    A line is text as the clock wrote it, in UTF-8, with a time or the seconds
    since the start in front, and is not read any further. It can hold the names
    of networks, addresses, the host of the MQTT broker and the output of
    scripts, so every line is private. ``lines`` and the unknown keys are left
    out of ``repr`` and ``str``, which show ``next`` and the number of lines,
    and the messages of errors show no value. ``model_dump``,
    ``model_dump_json``, ``==``, ``model_extra`` and the attributes do use them.

    Both fields are required, and an answer with more lines than ``next`` says
    is not valid. Nothing here was seen on a hardware clock.
    """

    next: StrictInt = Field(ge=0, le=_UINT32_MAX)
    lines: list[StrictStr] = Field(repr=False)

    @model_validator(mode="after")
    def _check_the_count(self) -> "LogPage":
        if len(self.lines) > self.next:
            raise ValueError("the page holds more lines than its number says")
        return self

    @property
    def first(self) -> int | None:
        """Return the number of the first line of the page, or None if it is empty."""
        if not self.lines:
            return None
        return self.next - len(self.lines) + 1

    def __repr_args__(self) -> Iterator[tuple[str | None, Any]]:
        # The unknown keys are in model_extra, which the default repr shows.
        yield "next", self.next
        yield "line_count", len(self.lines)
