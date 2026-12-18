"""The ``oauth`` methods of the clients."""

from typing import TYPE_CHECKING

from pydantic import SecretStr

from awtrixng._requests.oauth import (
    finish_sign_in,
    get_sign_in,
    list_sign_ins,
    set_client,
    sign_out,
    start_sign_in,
)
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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. The capabilities are read once and cached.
        By the upstream description the flag is true only while scripting is
        on, and the routes answer 404 otherwise, which raises ``NotFoundError``
        and makes the next call read the capabilities again.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. A script that does not exist and a script
        without an ``@oauth`` line are answered alike with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with a line was
        answered with 200 and the keys of the list entry, and ``error`` only
        after a failed sign-in. A script without a line, a name that no script
        has and a name with a dot were all answered with 404, the code
        ``notFound`` and the message ``no @oauth line``. A line that could not
        be used was answered with 200 and ``invalid``, with ``provider`` and
        ``scope`` empty. Nothing was seen on a TC002.
        """
        return self._client._send(get_sign_in(name))

    def finish(
        self, name: str, *, code: str | SecretStr, state: str | SecretStr
    ) -> None:
        """Hand the code and the state of the provider to the clock.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: ``code`` and ``state`` are secrets of the sign-in. By the
        upstream description the clock sends the code to the token address of the
        script as soon as it has answered, which is the one route that makes it
        send a request of its own to the provider. The call is not undone by
        anything here, and a code is valid once. Neither value is shown in
        ``repr``, in an error or in a log record.

        Both are what the provider put into the address that it sent the browser
        to, the ``code`` and the ``state`` of the query of the redirect address.
        ``state`` must be that of the last ``start`` of the script. Both are a
        ``str`` or a ``SecretStr`` of 1 to 4096 bytes as UTF-8, and neither can be
        the text of the mask of a secret. ``ValueError`` is raised before
        anything is sent for any other input, with a message that names the field
        and never the value. The tighter rule of the clock for the code, 1 to
        2048 printable ASCII characters, is not checked here: it answers 422
        (``InvalidValueError``) with the message ``invalid code``.

        The clock answers 202 and ``{"ok": true}`` once it has taken the code. A
        200 is not taken for it and raises ``ApiError``. Nothing waits for the
        exchange, and nothing is returned: read ``get(name).state``. By the
        upstream description it is ``"pending"`` while the exchange runs, then
        ``"signedIn"`` or ``"error"`` with the reason in ``error``. By the
        upstream description the clock answers 422 with the message ``sign-in
        expired or unknown`` for a state that is not the pending one, one that
        expired after 10 minutes and one whose exchange is running, before it
        looks at the code.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.
        Nothing here asks for a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again with the same body.

        Seen on awtrix-linux in a plain container, with hosts that end in
        ``.invalid`` and a code that was made up: a state that was not the
        pending one, an earlier state after a second ``start``, a state after
        ``sign_out`` and a state that was used once were answered with 422 and
        ``sign-in expired or unknown``. With the state
        of the last ``start``, an empty code, a code with a tab and one of 2049
        characters were answered with 422 and ``invalid code``. A body without
        the code, without the state or with values that were no texts was
        answered with 422 and ``code and state required``. A made up code with the
        right state was answered with 202 and ``{"ok": true}``, and the next read
        showed ``error`` as the state, with the reason ``no connection``, as the
        address of the token pointed to the loopback address of the container,
        which refused it. A real code was never sent, and a TC002 was not asked.
        """
        self._client._send(finish_sign_in(name, code=code, state=state))

    def start(self, name: str) -> str:
        """Start the sign-in of the script ``name`` and return the address to open.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: the address is a secret of the sign-in. By the upstream
        description it holds the client ID, the redirect address and a state
        with the ``Origin`` that the request sent, the name of the script and a
        random value, and it is valid for 10 minutes. It must not be logged,
        shown to others or kept longer than that. It is never part of an error or
        of a log record here, and the return value is a plain ``str``, which the
        caller has to protect. A second ``start`` replaces the first one, so that
        the state of an earlier address is no longer taken.

        Open the address in a browser. The provider then sends the browser to the
        redirect address, which carries the ``code`` and the ``state`` that
        ``finish`` takes. Nothing waits for the sign-in: read ``get(name).state``
        to see where it is. The address must be ``https`` with a host, with a
        valid port if one is named, and without user information, whitespace or
        control characters: any other answer raises ``InvalidResponseError``, with
        no part of the answer.

        By the upstream description the clock needs a saved client ID, and for a
        script without ``pkce`` a saved client secret as well. It answers 422
        (``InvalidValueError``) with the message ``client id missing`` or
        ``client secret missing`` otherwise. ``set_client`` saves them.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock,
        which the state of the address names as well. The clock answers 403
        (``ForbiddenError``) if they are not as it expects. Nothing here asks for
        a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again, while a script whose line cannot be used is answered with 422
        (``InvalidValueError``) and the message ``no @oauth line``.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux in a plain container with the host ``.invalid`` in
        the line and a client ID that was made up: the answer was 200 and
        ``{"url": ...}`` with ``response_type=code``, ``client_id``,
        ``redirect_uri``, ``scope`` and ``state``, and with ``code_challenge`` and
        ``code_challenge_method=S256`` for a script with ``pkce``. The state
        decoded as base64url to the keys ``r`` with the ``Origin`` that was sent,
        ``a`` with the name and ``n`` with a random value. Every call gave a new
        state and made the earlier one unknown. Without a saved client ID the
        answer was 422 with ``client id missing``, and for a script without
        ``pkce`` and without a saved secret ``client secret missing``. A body of
        ``{}``, an empty body and a body with an unknown key were all taken.
        Nothing was seen on a TC002.
        """
        return self._client._send(start_sign_in(name))

    def set_client(
        self,
        name: str,
        *,
        client_id: str | None = None,
        client_secret: str | SecretStr | None = None,
        clear_secret: bool | None = None,
    ) -> None:
        """Save the client ID and the client secret that the script ``name`` uses.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        Only the fields that are given are sent, and the clock keeps the others.
        At least one must be given. ``client_id`` and ``client_secret`` are
        texts of 1 to 4096 bytes as UTF-8, the limit of the upstream description,
        and ``client_secret`` can be a ``SecretStr`` as well. ``clear_secret=True``
        removes the saved secret, and it is refused together with a
        ``client_secret``. ``ValueError`` is raised before anything is sent for
        any other input, such as an empty text, a ``clear_secret`` of ``False``,
        a value of another type or the text of the mask of a secret, with a
        message that names the field and never the value. The whole body is
        limited to 8192 bytes, and ``PayloadTooLargeError`` is raised for a
        larger one before it is sent. Nothing is returned. The secret is never
        shown in ``repr``, in an error or in a log record.

        By the upstream description an empty secret on the wire means that the
        saved secret is kept, so ``client_secret=""`` is refused and
        ``clear_secret=True`` is the way to remove it. A ``client_id`` that
        differs from the saved one signs the script out: its tokens and its last
        error are dropped. The tighter rules of the clock, a client ID of at
        most 256 and a secret of at most 512 printable ASCII characters, are not
        checked here: the clock answers 422 (``InvalidValueError``) with the
        message ``invalid client id`` or ``invalid client secret``, and
        ``storage failed`` if it could not save.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.
        Nothing here asks for a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again with the same body.

        Seen on awtrix-linux in a plain container: every valid change was
        answered with 422 and ``storage failed``. With a data folder below a
        folder that the program could write to, a change was answered with 200
        and ``{"ok": true}``, an empty
        body and ``{}`` changed nothing, a ``clientId`` of 256 characters was
        taken and one of 257 was answered with 422 and ``invalid client id``, a
        secret of 513 characters with ``invalid client secret``, and a value of
        another type with ``invalid field``. An empty secret kept the saved one,
        and ``clearSecret`` removed it also together with a secret. A script
        with a line that could not be used was answered with 422 and
        ``no @oauth line``. Nothing was seen on a TC002.
        """
        self._client._send(
            set_client(
                name,
                client_id=client_id,
                client_secret=client_secret,
                clear_secret=clear_secret,
            )
        )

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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. A script that does not exist and a script
        without an ``@oauth`` line are answered alike with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again.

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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. The capabilities are read once and cached.
        By the upstream description the flag is true only while scripting is
        on, and the routes answer 404 otherwise, which raises ``NotFoundError``
        and makes the next call read the capabilities again.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. A script that does not exist and a script
        without an ``@oauth`` line are answered alike with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again.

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

        The clock must report the capability flag ``oauth`` and have the
        platform ``tc002`` or ``linux``, otherwise ``UnsupportedFeatureError``
        is raised before the request is sent. On a paired ESP32 or ESP32-S3
        clock the flag names the modules of the script host, which the clock
        itself does not have, so ``UnsupportedFeatureError`` is raised there
        before the request is sent. A script that does not exist and a script
        without an ``@oauth`` line are answered alike with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again.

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

    async def set_client(
        self,
        name: str,
        *,
        client_id: str | None = None,
        client_secret: str | SecretStr | None = None,
        clear_secret: bool | None = None,
    ) -> None:
        """Save the client ID and the client secret that the script ``name`` uses.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        Only the fields that are given are sent, and the clock keeps the others.
        At least one must be given. ``client_id`` and ``client_secret`` are
        texts of 1 to 4096 bytes as UTF-8, the limit of the upstream description,
        and ``client_secret`` can be a ``SecretStr`` as well. ``clear_secret=True``
        removes the saved secret, and it is refused together with a
        ``client_secret``. ``ValueError`` is raised before anything is sent for
        any other input, such as an empty text, a ``clear_secret`` of ``False``,
        a value of another type or the text of the mask of a secret, with a
        message that names the field and never the value. The whole body is
        limited to 8192 bytes, and ``PayloadTooLargeError`` is raised for a
        larger one before it is sent. Nothing is returned. The secret is never
        shown in ``repr``, in an error or in a log record.

        By the upstream description an empty secret on the wire means that the
        saved secret is kept, so ``client_secret=""`` is refused and
        ``clear_secret=True`` is the way to remove it. A ``client_id`` that
        differs from the saved one signs the script out: its tokens and its last
        error are dropped. The tighter rules of the clock, a client ID of at
        most 256 and a secret of at most 512 printable ASCII characters, are not
        checked here: the clock answers 422 (``InvalidValueError``) with the
        message ``invalid client id`` or ``invalid client secret``, and
        ``storage failed`` if it could not save.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.
        Nothing here asks for a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again with the same body.

        Seen on awtrix-linux in a plain container: every valid change was
        answered with 422 and ``storage failed``. With a data folder below a
        folder that the program could write to, a change was answered with 200
        and ``{"ok": true}``, an empty
        body and ``{}`` changed nothing, a ``clientId`` of 256 characters was
        taken and one of 257 was answered with 422 and ``invalid client id``, a
        secret of 513 characters with ``invalid client secret``, and a value of
        another type with ``invalid field``. An empty secret kept the saved one,
        and ``clearSecret`` removed it also together with a secret. A script
        with a line that could not be used was answered with 422 and
        ``no @oauth line``. Nothing was seen on a TC002.
        """
        await self._client._send(
            set_client(
                name,
                client_id=client_id,
                client_secret=client_secret,
                clear_secret=clear_secret,
            )
        )

    async def start(self, name: str) -> str:
        """Start the sign-in of the script ``name`` and return the address to open.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: the address is a secret of the sign-in. By the upstream
        description it holds the client ID, the redirect address and a state
        with the ``Origin`` that the request sent, the name of the script and a
        random value, and it is valid for 10 minutes. It must not be logged,
        shown to others or kept longer than that. It is never part of an error or
        of a log record here, and the return value is a plain ``str``, which the
        caller has to protect. A second ``start`` replaces the first one, so that
        the state of an earlier address is no longer taken.

        Open the address in a browser. The provider then sends the browser to the
        redirect address, which carries the ``code`` and the ``state`` that
        ``finish`` takes. Nothing waits for the sign-in: read ``get(name).state``
        to see where it is. The address must be ``https`` with a host, with a
        valid port if one is named, and without user information, whitespace or
        control characters: any other answer raises ``InvalidResponseError``, with
        no part of the answer.

        By the upstream description the clock needs a saved client ID, and for a
        script without ``pkce`` a saved client secret as well. It answers 422
        (``InvalidValueError``) with the message ``client id missing`` or
        ``client secret missing`` otherwise. ``set_client`` saves them.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock,
        which the state of the address names as well. The clock answers 403
        (``ForbiddenError``) if they are not as it expects. Nothing here asks for
        a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again, while a script whose line cannot be used is answered with 422
        (``InvalidValueError``) and the message ``no @oauth line``.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux in a plain container with the host ``.invalid`` in
        the line and a client ID that was made up: the answer was 200 and
        ``{"url": ...}`` with ``response_type=code``, ``client_id``,
        ``redirect_uri``, ``scope`` and ``state``, and with ``code_challenge`` and
        ``code_challenge_method=S256`` for a script with ``pkce``. The state
        decoded as base64url to the keys ``r`` with the ``Origin`` that was sent,
        ``a`` with the name and ``n`` with a random value. Every call gave a new
        state and made the earlier one unknown. Without a saved client ID the
        answer was 422 with ``client id missing``, and for a script without
        ``pkce`` and without a saved secret ``client secret missing``. A body of
        ``{}``, an empty body and a body with an unknown key were all taken.
        Nothing was seen on a TC002.
        """
        return await self._client._send(start_sign_in(name))

    async def finish(
        self, name: str, *, code: str | SecretStr, state: str | SecretStr
    ) -> None:
        """Hand the code and the state of the provider to the clock.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: ``code`` and ``state`` are secrets of the sign-in. By the
        upstream description the clock sends the code to the token address of the
        script as soon as it has answered, which is the one route that makes it
        send a request of its own to the provider. The call is not undone by
        anything here, and a code is valid once. Neither value is shown in
        ``repr``, in an error or in a log record.

        Both are what the provider put into the address that it sent the browser
        to, the ``code`` and the ``state`` of the query of the redirect address.
        ``state`` must be that of the last ``start`` of the script. Both are a
        ``str`` or a ``SecretStr`` of 1 to 4096 bytes as UTF-8, and neither can be
        the text of the mask of a secret. ``ValueError`` is raised before
        anything is sent for any other input, with a message that names the field
        and never the value. The tighter rule of the clock for the code, 1 to
        2048 printable ASCII characters, is not checked here: it answers 422
        (``InvalidValueError``) with the message ``invalid code``.

        The clock answers 202 and ``{"ok": true}`` once it has taken the code. A
        200 is not taken for it and raises ``ApiError``. Nothing waits for the
        exchange, and nothing is returned: read ``get(name).state``. By the
        upstream description it is ``"pending"`` while the exchange runs, then
        ``"signedIn"`` or ``"error"`` with the reason in ``error``. By the
        upstream description the clock answers 422 with the message ``sign-in
        expired or unknown`` for a state that is not the pending one, one that
        expired after 10 minutes and one whose exchange is running, before it
        looks at the code.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-OAuth: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.
        Nothing here asks for a confirmation: the option is the decision.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. The clock must report the capability flag
        ``oauth`` and have the platform ``tc002`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. On a
        paired ESP32 or ESP32-S3 clock the flag names the modules of the script
        host, which the clock itself does not have, so
        ``UnsupportedFeatureError`` is raised there before the request is sent.
        A script without an ``@oauth`` line is answered with 404
        (``NotFoundError``), which makes the next call read the capabilities
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (503) is asked again with the same body.

        Seen on awtrix-linux in a plain container, with hosts that end in
        ``.invalid`` and a code that was made up: a state that was not the
        pending one, an earlier state after a second ``start``, a state after
        ``sign_out`` and a state that was used once were answered with 422 and
        ``sign-in expired or unknown``. With the state
        of the last ``start``, an empty code, a code with a tab and one of 2049
        characters were answered with 422 and ``invalid code``. A body without
        the code, without the state or with values that were no texts was
        answered with 422 and ``code and state required``. A made up code with the
        right state was answered with 202 and ``{"ok": true}``, and the next read
        showed ``error`` as the state, with the reason ``no connection``, as the
        address of the token pointed to the loopback address of the container,
        which refused it. A real code was never sent, and a TC002 was not asked.
        """
        await self._client._send(finish_sign_in(name, code=code, state=state))
