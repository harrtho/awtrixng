"""Requests about the API keys that the scripts declare."""

import json
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import Operation, Requirement

_PATH: Final = "/api/v1/secrets"
# The routes exist only where the capability flag secret is true, and no platform
# is named, as the flag tells whether the clock has them. By the upstream
# description they need scripting, and the flag is true only while it is on. The
# upstream pages mark the routes for the tc002 only.
_SECRETS: Final = Requirement("the API keys", flags=frozenset({"secret"}))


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
