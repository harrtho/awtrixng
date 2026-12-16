"""The ``oauth`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.oauth import get_sign_in, list_sign_ins, sign_out
from awtrixng.models.oauth import OAuthList, OAuthStatus

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class OAuthResource:
    """The sign-ins of the scripts with a provider. Use it as ``client.oauth``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self) -> OAuthList:
        """Read the sign-ins of all scripts that declare an ``@oauth`` line.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is an ``OAuthList``. ``redirect_uri`` is the address that the
        provider has to send the browser back to, and that is entered as the
        redirect address of the client at the provider. ``apps`` holds one
        ``OAuthStatus`` for each script that declares an ``@oauth`` line, and
        none for a script without one. A line that cannot be used is listed with
        ``invalid`` set. The client secret and the tokens are never returned, and
        ``client_secret_set`` only says that a secret is saved. Nothing is
        changed.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. By the
        upstream description the flag is true only while scripting is on, and
        the routes answer 404 otherwise, which raises ``NotFoundError`` and makes
        the next call read the capabilities again. ``AuthenticationError`` is
        raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities reported
        ``oauth`` as true while scripting was on and had no such flag after a
        restart with scripting off, when the route answered 404 with the message
        ``unknown route``. With scripting on the answer was 200 with
        ``Cache-Control: no-store``, ``redirectUri`` and ``apps``, with the
        scripts that declared a line in an order of the clock's own. Nothing was
        seen on a TC002.
        """
        return self._client._send(list_sign_ins())

    def get(self, name: str) -> OAuthStatus:
        """Read the sign-in of the script ``name``.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is an ``OAuthStatus``, as in the list. ``state`` tells where
        the sign-in is: by the upstream description ``"signedOut"``,
        ``"pending"`` while a code is exchanged, ``"signedIn"`` or ``"error"``
        with the reason in ``error``. The client secret and the tokens are never
        returned. Nothing is changed.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@oauth`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with a line was
        answered with 200 and the keys of the list entry, and ``error`` only
        after a failed sign-in. A script without a line, a name that no script
        has and a name with a dot were all answered with 404, the code
        ``notFound`` and the message ``no @oauth line``. A line that could not
        be used was answered with 200 and ``invalid``, with ``provider`` and
        ``scope`` empty. Nothing was seen on a TC002.
        """
        return self._client._send(get_sign_in(name))

    def sign_out(self, name: str) -> None:
        """Sign the script ``name`` out, and drop a sign-in that was started.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        By the upstream description the tokens and a sign-in that is pending are
        cleared, while the client ID and the client secret are kept, and the
        clock answers ``{"ok": true}`` also when nothing was signed in, so that
        the call can be repeated. Nothing is returned. Nothing here asks for a
        confirmation: ``allow_web_ui_routes=True`` is the decision, and the
        tokens that are cleared cannot be brought back without a new sign-in at
        the provider.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock as
        the client was given it. The clock answers 403 (``ForbiddenError``, code
        ``forbiddenOrigin``) if the ``Origin`` header does not name the address
        that the request was sent to as text, which a client behind a proxy or
        with another spelling of the host can cause.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@oauth`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with a line was
        answered with 200 and ``{"ok": true}``, also when nothing was signed in
        and for a line that could not be used. The client ID and the information
        that a client secret was saved were still there afterwards, and a sign-in
        that was started could no longer be finished. Without the header or
        without the ``Origin`` header the answer was 403 with the code
        ``forbiddenOrigin``, and for a name without a line 404 came first.
        Nothing was seen on a TC002.
        """
        self._client._send(sign_out(name))


class AsyncOAuthResource:
    """The sign-ins of the scripts with a provider. Use it as ``client.oauth``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self) -> OAuthList:
        """Read the sign-ins of all scripts that declare an ``@oauth`` line.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is an ``OAuthList``. ``redirect_uri`` is the address that the
        provider has to send the browser back to, and that is entered as the
        redirect address of the client at the provider. ``apps`` holds one
        ``OAuthStatus`` for each script that declares an ``@oauth`` line, and
        none for a script without one. A line that cannot be used is listed with
        ``invalid`` set. The client secret and the tokens are never returned, and
        ``client_secret_set`` only says that a secret is saved. Nothing is
        changed.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. By the
        upstream description the flag is true only while scripting is on, and
        the routes answer 404 otherwise, which raises ``NotFoundError`` and makes
        the next call read the capabilities again. ``AuthenticationError`` is
        raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities reported
        ``oauth`` as true while scripting was on and had no such flag after a
        restart with scripting off, when the route answered 404 with the message
        ``unknown route``. With scripting on the answer was 200 with
        ``Cache-Control: no-store``, ``redirectUri`` and ``apps``, with the
        scripts that declared a line in an order of the clock's own. Nothing was
        seen on a TC002.
        """
        return await self._client._send(list_sign_ins())

    async def get(self, name: str) -> OAuthStatus:
        """Read the sign-in of the script ``name``.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is an ``OAuthStatus``, as in the list. ``state`` tells where
        the sign-in is: by the upstream description ``"signedOut"``,
        ``"pending"`` while a code is exchanged, ``"signedIn"`` or ``"error"``
        with the reason in ``error``. The client secret and the tokens are never
        returned. Nothing is changed.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@oauth`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with a line was
        answered with 200 and the keys of the list entry, and ``error`` only
        after a failed sign-in. A script without a line, a name that no script
        has and a name with a dot were all answered with 404, the code
        ``notFound`` and the message ``no @oauth line``. A line that could not
        be used was answered with 200 and ``invalid``, with ``provider`` and
        ``scope`` empty. Nothing was seen on a TC002.
        """
        return await self._client._send(get_sign_in(name))

    async def sign_out(self, name: str) -> None:
        """Sign the script ``name`` out, and drop a sign-in that was started.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        By the upstream description the tokens and a sign-in that is pending are
        cleared, while the client ID and the client secret are kept, and the
        clock answers ``{"ok": true}`` also when nothing was signed in, so that
        the call can be repeated. Nothing is returned. Nothing here asks for a
        confirmation: ``allow_web_ui_routes=True`` is the decision, and the
        tokens that are cleared cannot be brought back without a new sign-in at
        the provider.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock as
        the client was given it. The clock answers 403 (``ForbiddenError``, code
        ``forbiddenOrigin``) if the ``Origin`` header does not name the address
        that the request was sent to as text, which a client behind a proxy or
        with another spelling of the host can cause.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``oauth``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@oauth`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with a line was
        answered with 200 and ``{"ok": true}``, also when nothing was signed in
        and for a line that could not be used. The client ID and the information
        that a client secret was saved were still there afterwards, and a sign-in
        that was started could no longer be finished. Without the header or
        without the ``Origin`` header the answer was 403 with the code
        ``forbiddenOrigin``, and for a name without a line 404 came first.
        Nothing was seen on a TC002.
        """
        await self._client._send(sign_out(name))
