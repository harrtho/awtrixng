"""Requests about the API keys that the scripts declare."""

import json
import re
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng.models.names import check_app_name
from awtrixng.models.secrets import SecretStatus

_PATH: Final = "/api/v1/secrets"
# The routes exist only where the capability flag secret is true, and no platform
# is named, as the flag tells whether the clock has them. By the upstream
# description they need scripting, and the flag is true only while it is on. The
# upstream pages mark the routes for the tc002 only.
_SECRETS: Final = Requirement("the API keys", flags=frozenset({"secret"}))
# By the upstream description every route that changes a key accepts only requests
# with this marker header and an Origin header that names the clock, as the web UI
# sends them.
_MARKER: Final = "X-Awtrix-Secret"
# The name of a key as the upstream description gives it: a letter or an
# underscore, then up to 23 letters, digits or underscores.
_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,23}", re.ASCII)


def _secrets_path(name: str) -> str:
    """Return the path of the API keys of a script, after the name was checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


def _check_key(key: object) -> str:
    """Return the name of a key after it has been checked.

    The message names the argument and the rule, and never the key.
    """
    if not isinstance(key, str):
        raise ValueError(  # noqa: TRY004
            f"key must be a str, not {type(key).__name__}"
        )
    if _KEY.fullmatch(key) is None:
        raise ValueError(
            "key must be 1 to 24 ASCII letters, digits or underscores, "
            "and must not begin with a digit"
        )
    return key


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
    capability flag ``secret``, and no platform is named.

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
    capability flag ``secret``, and no platform is named.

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
    must report the capability flag ``secret``, and no platform is named. The
    cached capabilities are kept.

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
