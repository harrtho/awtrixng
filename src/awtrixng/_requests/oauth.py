"""Requests about the sign-ins of the scripts with an OAuth provider."""

from typing import Final

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng.models.names import check_app_name
from awtrixng.models.oauth import OAuthList, OAuthStatus

_PATH: Final = "/api/v1/oauth"
# The routes exist only where the capability flag oauth is true, and no platform
# is named, as the flag tells whether the clock has them. By the upstream
# description they need scripting, and the flag is true only while it is on. The
# upstream pages mark the routes for the tc002 only.
_OAUTH: Final = Requirement("the script sign-ins", flags=frozenset({"oauth"}))
# By the upstream description every route that changes a sign-in accepts only
# requests with this marker header and an Origin header that names the clock, as
# the web UI sends them.
_MARKER: Final = "X-Awtrix-OAuth"


def _sign_in_path(name: str) -> str:
    """Return the path of the sign-in of a script, after the name was checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


def list_sign_ins() -> Operation[OAuthList]:
    """Read the sign-ins of all scripts that declare an ``@oauth`` line.

    The request is a ``GET`` without a body and without a query. The answer is
    read as an ``OAuthList``, which holds the redirect address and one
    ``OAuthStatus`` for each script with such a line, and none for a script
    without one. Neither a client secret nor a token is returned. The clock must
    report the capability flag ``oauth``, and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(OAuthList),
        requires=_OAUTH,
    )


def get_sign_in(name: str) -> Operation[OAuthStatus]:
    """Read the sign-in of the script ``name``.

    The request is a ``GET`` without a body and without a query. The answer is
    read as an ``OAuthStatus``. Neither a client secret nor a token is returned.
    The clock must report the capability flag ``oauth``, and no platform is
    named.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved
    words. A script that does not exist and a script without an ``@oauth`` line
    are answered alike with 404 (``NotFoundError``).
    """
    return Operation(
        method="GET",
        path=_sign_in_path(name),
        parse=model_parser(OAuthStatus),
        requires=_OAUTH,
    )


def sign_out(name: str) -> Operation[None]:
    """Sign the script ``name`` out, and drop a sign-in that was started.

    The request is a ``DELETE`` without a body and without a query. By the
    upstream description it clears the tokens and a sign-in that is pending, keeps
    the client ID and the client secret, and answers ``{"ok": true}`` also when
    nothing was signed in, so that it can be repeated. The answer must be
    ``{"ok": true}``, and nothing is returned.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-OAuth``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it, before anything is sent. The clock
    must report the capability flag ``oauth``, and no platform is named. The
    cached capabilities are kept.

    ``name`` must follow the rule of the name of an app, as for ``get_sign_in``.
    """
    return Operation(
        method="DELETE",
        path=_sign_in_path(name),
        parse=parse_ok,
        requires=_OAUTH,
        web_ui_header=_MARKER,
    )
