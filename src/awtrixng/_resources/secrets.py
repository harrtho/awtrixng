"""The ``secrets`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.secrets import list_secret_apps

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient

# The class bodies below have methods that are named like the builtins list and
# set, which the annotations after them would find instead of the types.
_Names = list[str]


class SecretsResource:
    """The API keys of the scripts. Use it as ``client.secrets``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self) -> _Names:
        """Read the names of the scripts that declare an ``@secret`` line.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is the list of the names, in an order of the clock's own, not
        sorted. A script whose ``@secret`` lines cannot be used is listed as well,
        and ``get`` tells why. No key and no value is part of the answer, and
        nothing is changed.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. By the
        upstream description the flag is true only while scripting is on, and the
        routes answer 404 otherwise, which raises ``NotFoundError`` and makes the
        next call read the capabilities again. ``AuthenticationError`` is raised
        for a wrong login, and a busy clock (503) is asked again. An answer that
        is no object with a list of texts in ``apps`` raises
        ``InvalidResponseError``, with no part of the answer.

        Seen on awtrix-linux in a plain container: the capabilities reported
        ``secret`` as true while scripting was on and had no such flag after a
        restart with scripting off, when the route answered 404 with the message
        ``unknown route``. With scripting on the answer was 200 with
        ``Cache-Control: no-store`` and ``apps``, which held every script with an
        ``@secret`` line, also one whose line was not valid. Nothing was seen on
        a TC002.
        """
        return self._client._send(list_secret_apps())


class AsyncSecretsResource:
    """The API keys of the scripts. Use it as ``client.secrets``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self) -> _Names:
        """Read the names of the scripts that declare an ``@secret`` line.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is the list of the names, in an order of the clock's own, not
        sorted. A script whose ``@secret`` lines cannot be used is listed as well,
        and ``get`` tells why. No key and no value is part of the answer, and
        nothing is changed.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. By the
        upstream description the flag is true only while scripting is on, and the
        routes answer 404 otherwise, which raises ``NotFoundError`` and makes the
        next call read the capabilities again. ``AuthenticationError`` is raised
        for a wrong login, and a busy clock (503) is asked again. An answer that
        is no object with a list of texts in ``apps`` raises
        ``InvalidResponseError``, with no part of the answer.

        Seen on awtrix-linux in a plain container: the capabilities reported
        ``secret`` as true while scripting was on and had no such flag after a
        restart with scripting off, when the route answered 404 with the message
        ``unknown route``. With scripting on the answer was 200 with
        ``Cache-Control: no-store`` and ``apps``, which held every script with an
        ``@secret`` line, also one whose line was not valid. Nothing was seen on
        a TC002.
        """
        return await self._client._send(list_secret_apps())
