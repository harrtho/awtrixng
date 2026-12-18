"""Requests about the API keys that the scripts declare."""

import json
import re
from collections.abc import Mapping
from typing import Final

from pydantic import SecretStr

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng.models.base import _parse_secret
from awtrixng.models.names import check_app_name
from awtrixng.models.secrets import SecretStatus

_PATH: Final = "/api/v1/secrets"
# The flag secret alone does not tell whether the clock has the routes: an esp32
# or esp32s3 clock paired with a script host reports the modules of the script
# host in its capabilities, the flag secret included, but has no route. The routes
# exist only on awtrix-linux, which serves them only while scripting is on, and
# the flag is true only then. The upstream pages mark the routes for the tc002. So
# both are needed: the platform tc002 or linux, and the flag. A platform that is
# not known sends the request when the flag is true.
_SECRETS: Final = Requirement(
    "the API keys",
    platforms=frozenset({"tc002", "linux"}),
    flags=frozenset({"secret"}),
)
# By the upstream description every route that changes a key accepts only requests
# with this marker header and an Origin header that names the clock, as the web UI
# sends them.
_MARKER: Final = "X-Awtrix-Secret"
# The name of a key as the upstream description gives it: a letter or an
# underscore, then up to 23 letters, digits or underscores.
_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,23}", re.ASCII)
# By the upstream description the route reads at most 16384 bytes of the body, and
# takes at most 512 UTF-8 bytes in a value. The limits are the same for every
# platform, so no platform is looked up to check them.
_BODY_LIMIT: Final = 16384
_VALUE_LIMIT: Final = 512
_SPACE: Final = 0x20
_DELETE: Final = 0x7F


def _secrets_path(name: str) -> str:
    """Return the path of the API keys of a script, after the name was checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


def _check_key(key: object, field: str = "key") -> str:
    """Return the name of a key after it has been checked.

    The message names the argument and the rule, and never the key.
    """
    if not isinstance(key, str):
        raise ValueError(  # noqa: TRY004
            f"{field} must be a str, not {type(key).__name__}"
        )
    if _KEY.fullmatch(key) is None:
        raise ValueError(
            f"{field} must be 1 to 24 ASCII letters, digits or underscores, "
            "and must not begin with a digit"
        )
    return key


def _check_value(value: object) -> str:
    """Return the text of a value of a key, after it has been checked.

    An empty text is the erase of the key and is allowed. The message names the
    argument and the rule, and never a key or a value.
    """
    try:
        text = _parse_secret(value).get_secret_value()
    except ValueError:
        failed = True
    else:
        failed = False
    if failed:
        raise ValueError(
            "a value of values must be a str or a SecretStr that is not the mask "
            "of a secret"
        )
    try:
        size = len(text.encode())
    except UnicodeEncodeError:
        size = -1
    # Raised outside of the handler, which holds the text.
    if size < 0:
        raise ValueError("a value of values must be text that can be written as UTF-8")
    if size > _VALUE_LIMIT:
        raise ValueError(f"a value of values must be at most {_VALUE_LIMIT} bytes")
    if any(ord(char) < _SPACE or ord(char) == _DELETE for char in text):
        raise ValueError("a value of values must hold no control character")
    return text


def _parse_apps(status: int, headers: Mapping[str, str], content: bytes) -> list[str]:
    """Return the names from ``{"apps": [...]}``.

    ``ValueError`` is raised for any other answer, without its content.
    """
    answer = json.loads(content)
    apps = answer.get("apps") if isinstance(answer, dict) else None
    if not isinstance(apps, list) or not all(isinstance(app, str) for app in apps):
        raise ValueError("expected an object with a list of names in apps")
    return apps


def list_secret_apps() -> Operation[list[str]]:
    """Read the names of the scripts that declare an ``@secret`` line.

    The request is a ``GET`` without a body and without a query. The answer is
    read as the list of the names in ``apps``, in the order of the clock, which is
    not sorted. Nothing about a key is returned, and no value ever is. A script
    whose lines cannot be used is listed as well. The clock must report the
    capability flag ``secret`` and have the platform ``tc002`` or ``linux``.

    The names are returned as the clock sends them and are not checked against
    the rule of the name of an app: ``InvalidResponseError`` is raised only if
    the answer is no object with a list of texts in ``apps``, without any part of
    the answer.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=_parse_apps,
        requires=_SECRETS,
    )


def get_secret_keys(name: str) -> Operation[SecretStatus]:
    """Read the API keys that the script ``name`` declares.

    The request is a ``GET`` without a body and without a query. The answer is
    read as a ``SecretStatus``, which lists the keys with their label, help, hosts
    and whether a value is saved, or says in ``invalid`` why the ``@secret`` lines
    cannot be used. No value is ever returned. The clock must report the
    capability flag ``secret`` and have the platform ``tc002`` or ``linux``.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved words.
    A script that does not exist and a script without an ``@secret`` line are
    answered alike with 404 (``NotFoundError``).
    """
    return Operation(
        method="GET",
        path=_secrets_path(name),
        parse=model_parser(SecretStatus),
        requires=_SECRETS,
    )


def delete_secret(name: str, key: str) -> Operation[None]:
    """Erase the value of the API key ``key`` of the script ``name``.

    The request is a ``DELETE`` without a body and without a query. By the upstream
    description it is the same as saving the empty value for the key, and it
    answers ``{"ok": true}`` also when the key has no value, so that it can be
    repeated. The answer must be ``{"ok": true}``, and nothing is returned.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-Secret``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it, before anything is sent. The clock
    must report the capability flag ``secret`` and have the platform ``tc002`` or
    ``linux``. The cached capabilities are kept.

    ``name`` must follow the rule of the name of an app, as for
    ``get_secret_keys``. ``key`` must be a ``str`` of 1 to 24 ASCII letters,
    digits or underscores that does not begin with a digit. ``ValueError`` is
    raised for any other input, before anything is sent; the message never holds
    the name or the key, except one of the four reserved words for the name. A
    key that the script does not declare is answered with 422
    (``InvalidValueError``).
    """
    return Operation(
        method="DELETE",
        path=f"{_secrets_path(name)}/{quote_segment(_check_key(key))}",
        parse=parse_ok,
        requires=_SECRETS,
        web_ui_header=_MARKER,
    )


def set_secrets(name: str, values: Mapping[str, str | SecretStr]) -> Operation[None]:
    """Save the values of API keys of the script ``name``, all or none.

    The request is a ``PUT`` whose body is the JSON object of ``values``, compact
    and in the order of the mapping. The body is built here, so a later change of
    the mapping is not seen. By the upstream description the clock checks every
    key before it saves any, so that a request that it refuses changes nothing,
    and a key that is not in the body keeps its value. A value of ``""`` erases
    the key. The answer must be ``{"ok": true}``, and nothing is returned. The
    values are written as text here and nowhere else: not in ``repr`` of the
    operation, and not in an error.

    ``values`` must be a mapping that is not empty, from the names of keys to a
    ``str`` or a ``SecretStr``. A key follows the rule of ``delete_secret``. A
    value is text that can be written as UTF-8, has at most 512 bytes, holds no
    control character (below U+0020, or U+007F), and is not the text of the mask
    of a secret; ``""`` is allowed and erases the key. These limits are those of
    the clock, which answers 422 for a value that breaks them. ``ValueError`` is
    raised for any other input, before anything is sent, with a message that
    names the argument and the rule, and never a name, a key or a value. The body
    is limited to 16384 bytes for every platform, and ``PayloadTooLargeError`` is
    raised for a larger one before it is sent.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-Secret``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it. The clock must report the capability
    flag ``secret`` and have the platform ``tc002`` or ``linux``. ``name`` must
    follow the rule of the name of an app, as for ``get_secret_keys``.
    """
    path = _secrets_path(name)
    if not isinstance(values, Mapping):
        raise ValueError(  # noqa: TRY004
            f"values must be a mapping, not {type(values).__name__}"
        )
    if not values:
        raise ValueError("values must not be empty")
    body = {
        _check_key(key, "a key of values"): _check_value(value)
        for key, value in values.items()
    }
    return Operation(
        method="PUT",
        path=path,
        json_body=body,
        parse=parse_ok,
        requires=_SECRETS,
        body_limit=_BODY_LIMIT,
        web_ui_header=_MARKER,
    )
