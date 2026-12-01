"""The request for what a clock offers, and the cache of its answer."""

from collections.abc import Callable
from dataclasses import dataclass

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.capabilities import Capabilities


def get_capabilities() -> Operation[Capabilities]:
    """Read what the clock offers."""
    return Operation(
        method="GET", path="/api/v1/capabilities", parse=model_parser(Capabilities)
    )


@dataclass
class _Entry:
    capabilities: Capabilities | None = None


class CapabilityCache:
    """The capabilities that a client read last.

    Several threads can use it, as it only ever replaces references.
    """

    def __init__(self) -> None:
        self._entry = _Entry()

    @property
    def value(self) -> Capabilities | None:
        """What is cached, or ``None``."""
        return self._entry.capabilities

    def keeper(self) -> Callable[[Capabilities], None]:
        """Return the function that caches the answer of a request.

        Call this before the request is sent. If the cache is dropped before the
        function is called, the answer may be out of date and is not cached.
        """
        entry = self._entry

        def keep(capabilities: Capabilities) -> None:
            entry.capabilities = capabilities

        return keep

    def drop(self) -> None:
        """Forget what is cached and what requests under way will answer."""
        self._entry = _Entry()
