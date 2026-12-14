"""A stand-in for the log of a clock, with the semantics of the firmware.

The ring keeps the newest lines, each line has a number, and the numbers start at
0 with the program. ``answer`` gives the lines after a number, as the route does.
"""

from dataclasses import dataclass, field

RING_LINES = 34
UINT32_MAX = 2**32 - 1


@dataclass
class FakeLog:
    """The log of a clock: a ring of ``capacity`` lines and a counter."""

    capacity: int = RING_LINES
    newest: int = 0
    lines: list[str] = field(default_factory=list)

    def append(self, text: str | None = None) -> str:
        """Add a line and return it. The line holds its own number by default."""
        self.newest += 1
        line = text if text is not None else f"line {self.newest}"
        self.lines.append(line)
        del self.lines[: max(0, len(self.lines) - self.capacity)]
        return line

    def extend(self, count: int) -> None:
        for _ in range(count):
            self.append()

    def restart(self) -> None:
        """Start the program again: the numbers start at 0, and the ring is empty."""
        self.newest = 0
        self.lines = []

    def answer(self, after: int = 0) -> tuple[int, list[str]]:
        """Return ``next`` and the lines with a number above ``after``."""
        after = min(max(after, 0), UINT32_MAX)
        first = self.newest - len(self.lines) + 1
        skip = max(0, after + 1 - first)
        return self.newest, self.lines[skip:]
