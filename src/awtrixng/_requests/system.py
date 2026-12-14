"""Requests about the configuration of the system of the clock."""

import json
from collections.abc import Mapping
from typing import Final

from pydantic import SecretStr

from awtrixng._requests.base import Operation, list_parser, model_parser
from awtrixng.models.base import _wire_dump
from awtrixng.models.system import (
    _SECRET_FIELDS,
    SystemConfig,
    SystemUpdate,
    WifiNetwork,
    _empty_secret_message,
)

_PATH: Final = "/api/v1/system"
_SCAN_PATH: Final = "/api/v1/system/wifi-scan"
_parse_networks = list_parser(WifiNetwork)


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


def update_system(update: SystemUpdate) -> Operation[SystemConfig]:
    """Change the configuration of the system, and read it from the answer.

    The request is a ``PUT`` with only the fields that ``update`` sets. The body
    is built here, so a later change of ``update`` is not seen, and the models
    in it are validated again. It is the only place where the secrets are
    written as text, and they are in the body of the request and nowhere else:
    not in ``repr`` of the operation, and not in the answer, which the clock
    sends without them. ``ValueError`` is raised for an ``update`` that is no
    ``SystemUpdate``, one that sets nothing, and a secret that is empty, as the
    clock ignores an empty secret and keeps the stored one. The messages name
    fields and types and never values. The answer is read as a
    ``SystemConfig``. The cached capabilities are dropped once the request has
    been sent, whether it succeeds or not, as a change can alter what the clock
    reports.
    """
    if not isinstance(update, SystemUpdate):
        raise ValueError(  # noqa: TRY004
            f"update must be a SystemUpdate, not {type(update).__name__}"
        )
    for name in _SECRET_FIELDS:
        secret = getattr(update, name, None)
        text = secret.get_secret_value() if isinstance(secret, SecretStr) else secret
        # Anything else that is no text is refused by the validation below.
        if isinstance(text, str) and not text:
            raise ValueError(_empty_secret_message(name))
    body = _wire_dump(update, reveal_secrets=True)
    if not body:
        raise ValueError("update sets nothing: set at least one field")
    return Operation(
        method="PUT",
        path=_PATH,
        json_body=body,
        parse=model_parser(SystemConfig),
        drops_capabilities=True,
    )


def _parse_scan(
    status: int, headers: Mapping[str, str], content: bytes
) -> list[WifiNetwork] | None:
    if status == 202:
        # The clock is still scanning. Anything else than this is no answer to it.
        answer = json.loads(content)
        if not isinstance(answer, dict) or answer.get("scanning") is not True:
            raise ValueError("expected an object in which scanning is true")
        return None
    return _parse_networks(status, headers, content)


def get_wifi_scan(timeout: float | None = None) -> Operation[list[WifiNetwork] | None]:
    """Ask the clock for the Wi-Fi networks that it found, once.

    The request is a ``GET`` without a body or a query. The first one starts a
    scan, and the clock answers ``202`` with ``{"scanning": true}`` while it
    starts and runs, which is read as ``None``. The answer ``200`` holds the list
    of the networks, which can be empty, and is read as a list of ``WifiNetwork``
    in the order of the clock. A ``202`` with another body is no valid answer.
    ``timeout`` is used instead of the timeout of the client, in seconds. The
    request needs no capability of the clock and drops none.
    """
    return Operation(
        method="GET",
        path=_SCAN_PATH,
        success=frozenset({200, 202}),
        parse=_parse_scan,
        timeout=timeout,
    )
