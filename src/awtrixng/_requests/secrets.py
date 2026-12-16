"""Requests about the API keys that the scripts declare."""

import json
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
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


def _secrets_path(name: str) -> str:
    """Return the path of the API keys of a script, after the name was checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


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
