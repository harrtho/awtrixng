"""The ``oauth`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.oauth import list_sign_ins
from awtrixng.models.oauth import OAuthList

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
