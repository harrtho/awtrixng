"""Requests about the configuration of the system of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.system import SystemConfig

_PATH: Final = "/api/v1/system"


def get_system(*, include_secrets: bool = False) -> Operation[SystemConfig]:
    """Read the configuration of the system of the clock.

    The request is a ``GET`` without a body. The query is ``secrets=1`` if
    ``include_secrets`` is ``True``, and there is no query at all if it is
    ``False``: the clock gives the secrets for any ``secrets`` parameter, also
    ``secrets=0``, so that parameter is never sent to say no. ``ValueError`` is
    raised for an ``include_secrets`` that is not a ``bool``, and the message
    names the argument and the type, never the value. The answer is read as a
    ``SystemConfig`` whose errors show no value, as it can hold secrets.
    """
    if not isinstance(include_secrets, bool):
        raise ValueError(  # noqa: TRY004
            f"include_secrets must be a bool, not {type(include_secrets).__name__}"
        )
    return Operation(
        method="GET",
        path=_PATH,
        query={"secrets": "1"} if include_secrets else {},
        parse=model_parser(SystemConfig),
    )
