"""Requests about the sign-ins of the scripts with an OAuth provider."""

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
# By the upstream description the routes read at most 8192 bytes of the body and
# take at most 4096 UTF-8 bytes in each string. The clock itself is stricter for
# some of them, and answers 422 then. The limits are the same for every platform,
# so no platform is looked up to check them.
_BODY_LIMIT: Final = 8192
_STRING_LIMIT: Final = 4096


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


def _check_text(value: object, field: str) -> str:
    """Return a client ID or a client secret, after it has been checked.

    The message names the field and the type or the rule, and never the value.
    """
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004
            f"{field} must be a str, not {type(value).__name__}"
        )
    try:
        size = len(value.encode())
    except UnicodeEncodeError:
        size = -1
    # Raised outside of the handler, which holds the text.
    if size < 0:
        raise ValueError(f"{field} must be text that can be written as UTF-8")
    if size == 0:
        raise ValueError(f"{field} must not be empty")
    if size > _STRING_LIMIT:
        raise ValueError(f"{field} must be at most {_STRING_LIMIT} bytes as UTF-8")
    return value


def _check_secret(value: object) -> str:
    """Return the text of a client secret that is a ``str`` or a ``SecretStr``."""
    try:
        secret = _parse_secret(value)
    except ValueError:
        failed = True
    else:
        failed = False
    if failed:
        raise ValueError(
            "client_secret must be a str or a SecretStr that is not the mask of a secret"
        )
    text = secret.get_secret_value()
    if text == "":
        raise ValueError(
            "client_secret must not be empty, as the clock keeps the saved secret "
            "for an empty one: use clear_secret=True to remove it"
        )
    return _check_text(text, "client_secret")


def set_client(
    name: str,
    *,
    client_id: str | None = None,
    client_secret: str | SecretStr | None = None,
    clear_secret: bool | None = None,
) -> Operation[None]:
    """Save the client ID and the client secret that the script ``name`` signs in with.

    The request is a ``POST`` whose body holds only the fields that are given, as
    compact JSON in the order ``clientId``, ``clientSecret`` and ``clearSecret``,
    and the last one only as ``true``. A field that is ``None`` is not given, and
    at least one must be given. The body is built here, so a later change of the
    arguments is not seen. The answer must be ``{"ok": true}``, and nothing is
    returned. The secret is written as text here and nowhere else: not in
    ``repr`` of the operation, and not in an error.

    ``client_id`` and ``client_secret`` must be a ``str`` that can be written as
    UTF-8 and holds 1 to 4096 bytes, and ``client_secret`` can be a ``SecretStr``
    as well, but not the text of its mask. The limits are those of the upstream
    description. ``clear_secret`` must be ``True`` or ``None``, and it cannot be
    given together with a ``client_secret``. ``ValueError`` is raised for any
    other input, before anything is sent, with a message that names the field and
    never the value. The body is limited to 8192 bytes for every platform, and
    ``PayloadTooLargeError`` is raised for a larger one before it is sent.

    By the upstream description an empty secret on the wire keeps the saved
    secret, so ``client_secret=""`` is refused and ``clear_secret=True`` removes
    it, and a ``client_id`` other than the saved one signs the script out and
    drops its tokens and its last error.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-OAuth``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it. The clock must report the capability
    flag ``oauth``, and no platform is named. ``name`` must follow the rule of the
    name of an app, as for ``get_sign_in``.
    """
    path = _sign_in_path(name)
    body: dict[str, object] = {}
    if client_id is not None:
        body["clientId"] = _check_text(client_id, "client_id")
    if client_secret is not None:
        body["clientSecret"] = _check_secret(client_secret)
    if clear_secret is not None:
        if clear_secret is not True:
            raise ValueError("clear_secret must be True or None")
        if client_secret is not None:
            raise ValueError("client_secret and clear_secret cannot be given together")
        body["clearSecret"] = True
    if not body:
        raise ValueError(
            "nothing is given: set client_id, client_secret or clear_secret"
        )
    return Operation(
        method="POST",
        path=path,
        json_body=body,
        parse=parse_ok,
        requires=_OAUTH,
        body_limit=_BODY_LIMIT,
        web_ui_header=_MARKER,
    )
