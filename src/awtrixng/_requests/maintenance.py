"""Requests that maintain the clock."""

from typing import Final

from awtrixng._requests.base import Operation, parse_ok, require_confirmation

_FACTORY_RESET_PATH: Final = "/api/v1/device/factory-reset"


def factory_reset_device(*, confirm: bool = False) -> Operation[None]:
    """Reset the clock to its factory state, which cannot be undone.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True``
    itself. The request has no body and no query. The clock answers before it
    erases and restarts, so the cached capabilities are dropped once the request
    has been sent, whether it succeeds or not.
    """
    require_confirmation(confirm, "Resetting the clock to its factory settings")
    return Operation(
        method="POST",
        path=_FACTORY_RESET_PATH,
        parse=parse_ok,
        drops_capabilities=True,
    )
