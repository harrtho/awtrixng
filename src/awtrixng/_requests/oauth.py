"""Requests about the sign-ins of the scripts with an OAuth provider."""

import json
from collections.abc import Mapping
from typing import Final
from urllib.parse import urlsplit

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
# The flag oauth alone does not tell whether the clock has the routes: an esp32 or
# esp32s3 clock paired with a script host reports the modules of the script host
# in its capabilities, the flag oauth included, but has no route. The routes exist
# only on awtrix-linux, which serves them only while scripting is on, and the
# flag is true only then. The upstream pages mark the routes for the tc002. So
# both are needed: the platform tc002 or linux, and the flag. A platform that is
# not known sends the request when the flag is true.
_OAUTH: Final = Requirement(
    "the script sign-ins",
    platforms=frozenset({"tc002", "linux"}),
    flags=frozenset({"oauth"}),
)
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
_SPACE: Final = 0x20
_DELETE: Final = 0x7F
_EMPTY_SECRET: Final = (
    "client_secret must not be empty, as the clock keeps the saved secret "
    "for an empty one: use clear_secret=True to remove it"
)


def _sign_in_path(name: str) -> str:
    """Return the path of the sign-in of a script, after the name was checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


def list_sign_ins() -> Operation[OAuthList]:
    """Read the sign-ins of all scripts that declare an ``@oauth`` line.

    The request is a ``GET`` without a body and without a query. The answer is
    read as an ``OAuthList``, which holds the redirect address and one
    ``OAuthStatus`` for each script with such a line, and none for a script
    without one. Neither a client secret nor a token is returned. The clock must
    report the capability flag ``oauth`` and have the platform ``tc002`` or
    ``linux``.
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
    The clock must report the capability flag ``oauth`` and have the platform
    ``tc002`` or ``linux``.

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
    must report the capability flag ``oauth`` and have the platform ``tc002`` or
    ``linux``. The cached capabilities are kept.

    ``name`` must follow the rule of the name of an app, as for ``get_sign_in``.
    """
    return Operation(
        method="DELETE",
        path=_sign_in_path(name),
        parse=parse_ok,
        requires=_OAUTH,
        web_ui_header=_MARKER,
    )


def _check_text(value: object, field: str, empty: str | None = None) -> str:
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
        raise ValueError(empty or f"{field} must not be empty")
    if size > _STRING_LIMIT:
        raise ValueError(f"{field} must be at most {_STRING_LIMIT} bytes as UTF-8")
    return value


def _secret_text(value: object, field: str, empty: str | None = None) -> str:
    """Return the text of a ``str`` or a ``SecretStr`` that is no mask, checked.

    The message names the field and the rule, and never the value.
    """
    try:
        secret = _parse_secret(value)
    except ValueError:
        failed = True
    else:
        failed = False
    if failed:
        raise ValueError(
            f"{field} must be a str or a SecretStr that is not the mask of a secret"
        )
    return _check_text(secret.get_secret_value(), field, empty)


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
    flag ``oauth`` and have the platform ``tc002`` or ``linux``. ``name`` must
    follow the rule of the name of an app, as for ``get_sign_in``.
    """
    path = _sign_in_path(name)
    body: dict[str, object] = {}
    if client_id is not None:
        body["clientId"] = _check_text(client_id, "client_id")
    if client_secret is not None:
        body["clientSecret"] = _secret_text(
            client_secret, "client_secret", _EMPTY_SECRET
        )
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


def _parse_authorize_url(
    status: int, headers: Mapping[str, str], content: bytes
) -> str:
    """Return the address from ``{"url": ...}``, which must be a plain https address.

    The address must be ``https`` with a host, may name a port only if it is a
    valid one (1 to 65535, not empty), and must hold no user information and no
    whitespace or control character. ``ValueError`` is raised for any other
    answer, without its content: the address carries the state and the client ID
    of the sign-in.
    """
    answer = json.loads(content)
    url = answer.get("url") if isinstance(answer, dict) else None
    if not isinstance(url, str) or not url:
        raise ValueError("expected an object with the address in url")
    if any(ord(char) <= _SPACE or ord(char) == _DELETE for char in url):
        raise ValueError("expected an address without whitespace or control characters")
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        raise ValueError("expected an address with a valid port") from None
    if port == 0 or parts.netloc.endswith(":"):
        raise ValueError("expected an address with a valid port")
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("expected an https address with a host")
    if "@" in parts.netloc:
        raise ValueError("expected an address without user information")
    return url


def start_sign_in(name: str) -> Operation[str]:
    """Start the sign-in of the script ``name`` and return the address to open.

    The request is a ``POST`` with the body ``{}``. By the upstream description
    the clock needs a saved client ID, and for a script without ``pkce`` a saved
    client secret as well, and answers 422 otherwise. The answer is read as the
    address of the page of the provider, which must be ``https`` with a host,
    with a valid port if one is named, and without user information, whitespace
    or control characters: ``InvalidResponseError`` is raised for any other
    answer, without its content.

    The address is a secret of the sign-in: by the upstream description it holds
    the client ID, the redirect address and a state that names the ``Origin`` that
    the request sent, the script and a random value, and it is valid for 10
    minutes. A second start replaces the first one. The address is never part of
    ``repr`` of the operation, of an error or of a log record.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-OAuth``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it. The clock must report the capability
    flag ``oauth`` and have the platform ``tc002`` or ``linux``. ``name`` must
    follow the rule of the name of an app, as for ``get_sign_in``.
    """
    return Operation(
        method="POST",
        path=f"{_sign_in_path(name)}/start",
        json_body={},
        parse=_parse_authorize_url,
        requires=_OAUTH,
        web_ui_header=_MARKER,
    )


def finish_sign_in(
    name: str, *, code: str | SecretStr, state: str | SecretStr
) -> Operation[None]:
    """Hand the code and the state that the provider returned to the clock.

    The request is a ``POST`` whose body is exactly ``{"code": code, "state":
    state}``, as compact JSON. By the upstream description the clock checks the
    state first and answers 422 for one that is not the state of the sign-in that
    is pending, and then takes a code of 1 to 2048 printable ASCII characters. It
    answers 202 and ``{"ok": true}``, and then exchanges the code with the
    provider in the background, which is the one route that makes the clock send a
    request of its own to the provider. Nothing is returned, and the exchange is
    not waited for: read the state of the sign-in with ``get_sign_in``. Any other
    status than 202, a 200 included, raises ``ApiError``.

    ``code`` and ``state`` are required and must each be a ``str`` or a
    ``SecretStr`` that can be written as UTF-8 and holds 1 to 4096 bytes, as
    far as the upstream description limits a string, and neither can be the text
    of the mask of a secret. ``ValueError`` is raised for any other input, before
    anything is sent, with a message that names the field and never the value.
    Both are secrets of the sign-in: they are written to the body and nowhere
    else, not in ``repr`` of the operation, not in an error and not in a log
    record. The body is limited to 8192 bytes for every platform.

    The route acts like the web UI: the operation has the marker header
    ``X-Awtrix-OAuth``, so a client sends the header with the value ``1`` and an
    ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it. The clock must report the capability
    flag ``oauth`` and have the platform ``tc002`` or ``linux``. ``name`` must
    follow the rule of the name of an app, as for ``get_sign_in``.
    """
    path = f"{_sign_in_path(name)}/code"
    body = {
        "code": _secret_text(code, "code"),
        "state": _secret_text(state, "state"),
    }
    return Operation(
        method="POST",
        path=path,
        json_body=body,
        parse=parse_ok,
        success=frozenset({202}),
        requires=_OAUTH,
        body_limit=_BODY_LIMIT,
        web_ui_header=_MARKER,
    )
