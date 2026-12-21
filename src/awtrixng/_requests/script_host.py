"""Requests about the script host that the clock is paired with."""

import re
from collections.abc import Mapping
from typing import Final

from pydantic import SecretStr

from awtrixng._requests.base import (
    Operation,
    Requirement,
    encode_json,
    model_parser,
    parse_ok,
)
from awtrixng.models.script_host import ScriptHostStatus

_PATH: Final = "/api/v1/scripthost"
# By the upstream description the script host is a feature of the ESP32 clocks,
# and awtrix-linux answered the route. The TC002 is left out by decision. A
# platform that is not known sends the request.
_STATUS: Final = Requirement(
    "the script host status", platforms=frozenset({"esp32", "esp32s3", "linux"})
)
# The same platforms for the actions: by the upstream description the route is
# one of the ESP32 clocks, and awtrix-linux served it. The TC002 is left out by
# decision. A platform that is not known sends the request.
_ACT: Final = Requirement(
    "the script host actions", platforms=frozenset({"esp32", "esp32s3", "linux"})
)
# The pairing key becomes the value of a header, so it is limited to the visible
# characters of ASCII, which holds no space, line break, NUL or letter beyond ASCII.
_KEY: Final = re.compile(r"[!-~]+")
# Named in the body by the builder, so that a field cannot take their place.
_RESERVED: Final = frozenset({"act", "key"})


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


def _key_text(key: object) -> str:
    """Return the text of a pairing key, or raise an error that shows no value."""
    text = key.get_secret_value() if isinstance(key, SecretStr) else key
    if not isinstance(text, str):
        raise TypeError("key must be a str or SecretStr")
    if not text:
        raise ValueError("key must not be empty")
    if _KEY.fullmatch(text) is None:
        raise ValueError("key must be made of visible ASCII characters, without spaces")
    return text


def act_script_host(
    key: SecretStr | str, act: str, fields: Mapping[str, object] | None = None
) -> Operation[None]:
    """Act for the scripts of the script host that the clock is paired with.

    The request is a ``POST`` with the JSON object ``{"act": act, ...fields}``,
    ``act`` first and the fields behind it in the order of the mapping. The
    pairing key is its only authentication: it is sent as ``Authorization:
    Bearer <key>`` in place of any login of the client, and is never part of
    the body, the ``repr``, a log or an error. The answer ``{"ok": true}`` is
    read as success. Nothing is checked of ``act`` and of the fields beyond what
    the request needs, so the clock decides which acts and fields it knows.

    ``TypeError`` is raised for a ``key`` that is neither a ``str`` nor a
    ``SecretStr``, an ``act`` that is no ``str``, and ``fields`` that is no
    mapping or has a name that is no ``str``. ``ValueError`` is raised for an
    empty ``key``, one with a character other than visible ASCII, an empty
    ``act``, a field called ``act`` or ``key``, and a value that cannot be written
    as JSON. No message shows a value. The platform of the clock must be an
    ESP32, an ESP32-S3 or awtrix-linux, and no capability flag is needed.
    """
    text = _key_text(key)
    if not isinstance(act, str):
        raise TypeError("act must be a str")
    if not act:
        raise ValueError("act must not be empty")
    if fields is None:
        fields = {}
    if not isinstance(fields, Mapping):
        raise TypeError("fields must be a mapping")
    if not all(isinstance(name, str) for name in fields):
        raise TypeError("the names of the fields must be str")
    if _RESERVED & set(fields):
        raise ValueError("a field must not be called act or key")
    body = {"act": act, **fields}
    # Checked here, so that a value that cannot be written is refused with the
    # message of the builder and before anything is read from the clock.
    encode_json(body)
    return Operation(
        method="POST",
        path=f"{_PATH}/act",
        json_body=body,
        parse=parse_ok,
        bearer=SecretStr(text),
        requires=_ACT,
    )
