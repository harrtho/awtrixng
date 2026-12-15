"""Requests about the script host that the clock is paired with."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.script_host import ScriptHostStatus

_PATH: Final = "/api/v1/scripthost"
# By the upstream description the script host is a feature of the ESP32 clocks,
# and awtrix-linux answered the route. The TC002 is left out by decision. A
# platform that is not known sends the request.
_STATUS: Final = Requirement(
    "the script host status", platforms=frozenset({"esp32", "esp32s3", "linux"})
)


def get_script_host(*, include_secrets: bool = False) -> Operation[ScriptHostStatus]:
    """Read the status of the script host that the clock is paired with.

    The request is a ``GET`` without a body. The query is ``secrets=1`` if
    ``include_secrets`` is ``True``, and there is no query at all if it is
    ``False``: the clock may take any ``secrets`` parameter as a yes, as it does
    for the system configuration, so that parameter is never sent to say no.
    ``ValueError`` is raised for an ``include_secrets`` that is not a ``bool``,
    and the message names the argument and the type, never the value. The
    answer is read as a ``ScriptHostStatus`` whose errors show no value, as it
    can hold the pairing key. The platform of the clock must be an ESP32, an
    ESP32-S3 or awtrix-linux, and no capability flag is needed.
    """
    if not isinstance(include_secrets, bool):
        raise ValueError(  # noqa: TRY004
            f"include_secrets must be a bool, not {type(include_secrets).__name__}"
        )
    return Operation(
        method="GET",
        path=_PATH,
        query={"secrets": "1"} if include_secrets else {},
        parse=model_parser(ScriptHostStatus),
        requires=_STATUS,
    )
