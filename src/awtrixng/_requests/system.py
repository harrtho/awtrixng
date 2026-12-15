"""Requests about the configuration of the system of the clock."""

import json
import re
from collections.abc import Mapping
from typing import Final

from pydantic import SecretStr

from awtrixng._requests.base import Operation, encode_json, list_parser, model_parser
from awtrixng.models.base import _SECRET_MASK, _wire_dump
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

# The longest name of a Wi-Fi network: 32 bytes, the limit of IEEE 802.11.
_SSID_MAX_BYTES: Final = 32
# The longest name of the clock that this library sends.
_HOSTNAME_MAX: Final = 32
# The most that a clock in setup mode takes in a request, by the upstream
# description.
_SETUP_BODY_MAX: Final = 1024
# A lone surrogate, which has no UTF-8 form and cannot be sent.
_SURROGATE: Final = re.compile("[\ud800-\udfff]")
# A name that is one DNS label: letters, digits and hyphens, none at the ends.
_HOSTNAME_LABEL: Final = re.compile(r"[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?", re.ASCII)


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


def wifi_setup_update(
    ssid: str, password: str | SecretStr | None, hostname: str | None
) -> SystemUpdate:
    """Check the values of a Wi-Fi setup, and return them as a ``SystemUpdate``.

    Nothing is sent. The update sets ``wifi_ssid``, ``wifi_pass`` unless
    ``password`` is ``None``, and ``hostname`` unless it is ``None``: these are
    the only fields that a clock in setup mode takes. ``ssid`` is a text that is
    not empty and has at most 32 bytes in UTF-8. ``password`` is a ``str``, a
    ``SecretStr`` or ``None``, which is an open network: the field is left out,
    and the clock keeps the password that it holds. An empty password is
    refused, as the clock ignores it, and so is the text of the mask of a
    secret. ``hostname`` is a DNS label of 1 to 32 letters, digits and hyphens
    with no hyphen at either end, and no ``.local``. The body of the request
    must not be longer than 1024 bytes. ``ValueError`` is raised for anything
    else, and its messages name the argument and show no value. The checks are
    a choice of this library, except the one of the length of the body, which
    follows the upstream description of the setup mode.
    """
    if not isinstance(ssid, str):
        raise ValueError(  # noqa: TRY004
            f"ssid must be a str, not {type(ssid).__name__}"
        )
    if not ssid:
        raise ValueError("ssid must not be empty: the clock refuses an empty name")
    if _SURROGATE.search(ssid):
        raise ValueError("ssid must not hold a lone surrogate, which has no UTF-8 form")
    if len(ssid.encode()) > _SSID_MAX_BYTES:
        raise ValueError(f"ssid must have at most {_SSID_MAX_BYTES} bytes in UTF-8")
    fields: dict[str, object] = {"wifi_ssid": ssid}
    if password is not None:
        text = (
            password.get_secret_value() if isinstance(password, SecretStr) else password
        )
        if not isinstance(text, str):
            raise ValueError(
                "password must be a str, a SecretStr or None, "
                f"not {type(password).__name__}"
            )
        if not text:
            raise ValueError(
                "password must not be empty: use None for an open network, as the "
                "clock ignores an empty password and keeps the stored one"
            )
        if _SURROGATE.search(text):
            raise ValueError(
                "password must not hold a lone surrogate, which has no UTF-8 form"
            )
        if text == _SECRET_MASK:
            raise ValueError("password must not be the text of the mask of a secret")
        fields["wifi_pass"] = password
    if hostname is not None:
        if not isinstance(hostname, str):
            raise ValueError(
                f"hostname must be a str or None, not {type(hostname).__name__}"
            )
        if len(hostname) > _HOSTNAME_MAX or not _HOSTNAME_LABEL.fullmatch(hostname):
            raise ValueError(
                f"hostname must be one name of 1 to {_HOSTNAME_MAX} letters, digits "
                "and hyphens, with no hyphen at either end and no .local"
            )
        fields["hostname"] = hostname
    update = SystemUpdate(**fields)  # type: ignore[arg-type]
    if len(encode_json(_wire_dump(update, reveal_secrets=True))) > _SETUP_BODY_MAX:
        raise ValueError(
            f"the values are too long: the body of the request must have at most "
            f"{_SETUP_BODY_MAX} bytes"
        )
    return update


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
