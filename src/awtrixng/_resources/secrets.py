"""The ``secrets`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.secrets import (
    delete_secret,
    get_secret_keys,
    list_secret_apps,
)
from awtrixng.models.secrets import SecretStatus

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

    def get(self, name: str) -> SecretStatus:
        """Read the API keys that the script ``name`` declares.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is a ``SecretStatus``. ``keys`` lists the keys in the order of
        the ``@secret`` lines of the script, each with its ``label`` and ``help``
        (``""`` where the line gives none), its ``hosts`` and ``is_set``, which
        says that a value is saved. A key that is declared and has no value is
        listed with ``is_set`` false. The value of a key is never returned, by any
        route. If the lines cannot be used, the answer is 200 with ``invalid``
        holding the reason and no ``keys``.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@secret`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with lines was
        answered with 200 and ``keys`` in the order of the lines, with ``label``
        and ``help`` empty where the line gave none, and ``hosts`` sorted and
        without a repeated host. A line without ``hosts``, with a key that is no
        name, with five lines, with a key that was declared twice, with an
        attribute that is not known, with a label of 200 characters or with a quote
        that was not closed was answered with 200 and ``invalid``, whose text began
        with ``@secret:`` and named the reason. A script without a line, a name
        that no script has, a name with a dot and a name of 33 characters were
        answered with 404, the code ``notFound`` and the message ``no @secret
        line``, while a path with a further segment was answered with 404 and
        ``unknown route``. A host that was no name, such as one with an
        underscore, was not refused. Nothing was seen on a TC002.
        """
        return self._client._send(get_secret_keys(name))

    def delete(self, name: str, key: str) -> None:
        """Erase the value of the API key ``key`` of the script ``name``.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: an erased key is gone. The clock never returns a value, so nothing
        here can bring it back: the key has to be typed in again, which is a thing
        for a person and not for a program that has no copy. Nothing here asks for
        a confirmation: ``allow_web_ui_routes=True`` is the decision.

        The call returns nothing. It is answered with ``{"ok": true}`` also for a
        key that has no value, so that it can be repeated. By the upstream
        description the other keys of the script keep their value.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``key`` must be a ``str`` of 1 to 24 ASCII
        letters, digits or underscores that does not begin with a digit.
        ``ValueError`` is raised for any other input, before anything is sent; the
        message never holds the name or the key, except one of the four reserved
        words for the name. A key of the right form that the script does not
        declare is answered with 422 (``InvalidValueError``) and the message
        ``unknown key``.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-Secret: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script without an ``@secret`` line is answered with
        404 (``NotFoundError``), which makes the next call read the capabilities
        again, while a script whose lines cannot be used is answered with 422 and
        the reason of the line. ``AuthenticationError`` is raised for a wrong
        login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a container with a data folder that the program
        could write to: a key with a value was erased, the next read showed
        ``is_set`` as false, and the same call again was answered with 200 and
        ``{"ok": true}`` too, as it was in a plain container for a key without a
        value. A key that the script does not declare was answered with 422 and
        ``unknown key``, and so were one of 25 characters, one with a leading
        digit and one with a dot when they were sent by hand: here they are
        refused before anything is sent. A script without a line and a name that
        no script has were answered with 404 and ``no @secret line``, before the
        check of the headers, which answered 403 and the code ``forbiddenOrigin``
        without the header, with another value than ``1`` and without the
        ``Origin`` header. Nothing was seen on a TC002.
        """
        self._client._send(delete_secret(name, key))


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

    async def get(self, name: str) -> SecretStatus:
        """Read the API keys that the script ``name`` declares.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        The answer is a ``SecretStatus``. ``keys`` lists the keys in the order of
        the ``@secret`` lines of the script, each with its ``label`` and ``help``
        (``""`` where the line gives none), its ``hosts`` and ``is_set``, which
        says that a value is saved. A key that is declared and has no value is
        listed with ``is_set`` false. The value of a key is never returned, by any
        route. If the lines cannot be used, the answer is 200 with ``invalid``
        holding the reason and no ``keys``.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``ValueError`` is raised for any other name,
        before anything is sent; the message never holds the name, except one of
        the four reserved words.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script that does not exist and a script without an
        ``@secret`` line are answered alike with 404 (``NotFoundError``), which
        makes the next call read the capabilities again. ``AuthenticationError``
        is raised for a wrong login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: a script with lines was
        answered with 200 and ``keys`` in the order of the lines, with ``label``
        and ``help`` empty where the line gave none, and ``hosts`` sorted and
        without a repeated host. A line without ``hosts``, with a key that is no
        name, with five lines, with a key that was declared twice, with an
        attribute that is not known, with a label of 200 characters or with a quote
        that was not closed was answered with 200 and ``invalid``, whose text began
        with ``@secret:`` and named the reason. A script without a line, a name
        that no script has, a name with a dot and a name of 33 characters were
        answered with 404, the code ``notFound`` and the message ``no @secret
        line``, while a path with a further segment was answered with 404 and
        ``unknown route``. A host that was no name, such as one with an
        underscore, was not refused. Nothing was seen on a TC002.
        """
        return await self._client._send(get_secret_keys(name))

    async def delete(self, name: str, key: str) -> None:
        """Erase the value of the API key ``key`` of the script ``name``.

        EXPERIMENTAL: the routes follow the upstream description, were seen on
        awtrix-linux only, and may still change.

        WARNING: an erased key is gone. The clock never returns a value, so nothing
        here can bring it back: the key has to be typed in again, which is a thing
        for a person and not for a program that has no copy. Nothing here asks for
        a confirmation: ``allow_web_ui_routes=True`` is the decision.

        The call returns nothing. It is answered with ``{"ok": true}`` also for a
        key that has no value, so that it can be repeated. By the upstream
        description the other keys of the script keep their value.

        ``name`` must follow the rule of the name of an app: 1 to 32 letters,
        digits, underscores or hyphens, and none of ``active``, ``next``,
        ``previous`` and ``order``. ``key`` must be a ``str`` of 1 to 24 ASCII
        letters, digits or underscores that does not begin with a digit.
        ``ValueError`` is raised for any other input, before anything is sent; the
        message never holds the name or the key, except one of the four reserved
        words for the name. A key of the right form that the script does not
        declare is answered with 422 (``InvalidValueError``) and the message
        ``unknown key``.

        The route acts like the web UI of the clock. The client must have been
        created with ``allow_web_ui_routes=True``, otherwise
        ``WebUiRoutesDisabledError`` is raised before anything is sent, also
        before the capabilities are read. The request then carries the header
        ``X-Awtrix-Secret: 1`` and an ``Origin`` header that names the clock. The
        clock answers 403 (``ForbiddenError``) if they are not as it expects.

        The clock must report the capability flag ``secret``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A script without an ``@secret`` line is answered with
        404 (``NotFoundError``), which makes the next call read the capabilities
        again, while a script whose lines cannot be used is answered with 422 and
        the reason of the line. ``AuthenticationError`` is raised for a wrong
        login, and a busy clock (503) is asked again.

        Seen on awtrix-linux in a container with a data folder that the program
        could write to: a key with a value was erased, the next read showed
        ``is_set`` as false, and the same call again was answered with 200 and
        ``{"ok": true}`` too, as it was in a plain container for a key without a
        value. A key that the script does not declare was answered with 422 and
        ``unknown key``, and so were one of 25 characters, one with a leading
        digit and one with a dot when they were sent by hand: here they are
        refused before anything is sent. A script without a line and a name that
        no script has were answered with 404 and ``no @secret line``, before the
        check of the headers, which answered 403 and the code ``forbiddenOrigin``
        without the header, with another value than ``1`` and without the
        ``Origin`` header. Nothing was seen on a TC002.
        """
        await self._client._send(delete_secret(name, key))
