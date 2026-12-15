"""The ``script_host`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.script_host import get_script_host
from awtrixng.models.script_host import ScriptHostStatus

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class ScriptHostResource:
    """The script host of the clock. Use it as ``client.script_host``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def status(self, *, include_secrets: bool = False) -> ScriptHostStatus:
        """Read the status of the script host that the clock is paired with.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``ScriptHostStatus``. ``mode`` is ``"off"`` without a
        script host and ``"remote"`` with one, ``host`` is its address (empty
        without one), ``link`` is ``"off"``, ``"resolving"``, ``"notFound"``,
        ``"down"`` or ``"up"``, and ``offers`` lists the script hosts that the
        clock heard (at most 4, each heard in the last 90 seconds, by the
        upstream description). ``mode`` and ``link`` are plain texts, so that a
        new value does not break the reading. The pairing key is in ``key`` only
        while ``mode`` is ``"remote"``, the key is not empty and
        ``include_secrets`` is ``True``. It is a ``SecretStr``, which shows a
        mask in ``repr``, ``str`` and the dumps, and ``get_secret_value()`` is
        the deliberate way to the text. The key is never part of a log record or
        of the message of an error.

        ``include_secrets`` can only be given by keyword, and must be a ``bool``,
        or ``ValueError`` is raised before anything is sent, with a message that
        names the argument and shows no value. With ``False`` there is no query.
        With ``True`` the query is ``secrets=1``, and the INFO log of httpx
        writes the whole URL with it. That shows that the key was asked for,
        never the key. The clock may take any ``secrets`` parameter as a yes, so
        ``secrets=0`` is never sent.

        The request for the secrets is answered with 403 if it comes from the
        page of another site, which was seen on awtrix-linux, so
        ``ForbiddenError`` is raised for that. The library sends no ``Origin``
        header, so it is not expected in normal use. ``AuthenticationError`` is
        raised for a wrong login, and a busy clock (503) is asked again. An
        answer that is not a JSON object, or that lacks ``mode``, ``host``,
        ``link`` or ``offers``, or holds a value of another type, raises
        ``InvalidResponseError`` with a message that shows no value. The
        platform must be an ``esp32``, an ``esp32s3`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known is let through. No capability flag is
        needed. The capabilities are read once and cached.

        Seen on awtrix-linux: ``mode`` ``"off"`` with an empty ``host`` and
        ``link`` ``"off"`` before a pairing, and ``"remote"`` with ``"notFound"``
        for a host that does not resolve and ``"down"`` for one that refuses the
        connection, once the clock had been restarted. Until the restart the
        link stayed ``"off"``; by the upstream description the link is made at
        the start. ``offers`` was empty in every state. The values
        ``"resolving"`` and ``"up"`` and a non-empty ``offers`` are the upstream
        description and were not seen. Nothing was seen on an ESP32 or a TC002.
        The name of this resource is not the field ``script_host`` of
        ``SystemConfig``, which holds the address that is set.
        """
        return self._client._send(get_script_host(include_secrets=include_secrets))


class AsyncScriptHostResource:
    """The script host of the clock. Use it as ``client.script_host``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def status(self, *, include_secrets: bool = False) -> ScriptHostStatus:
        """Read the status of the script host that the clock is paired with.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``ScriptHostStatus``. ``mode`` is ``"off"`` without a
        script host and ``"remote"`` with one, ``host`` is its address (empty
        without one), ``link`` is ``"off"``, ``"resolving"``, ``"notFound"``,
        ``"down"`` or ``"up"``, and ``offers`` lists the script hosts that the
        clock heard (at most 4, each heard in the last 90 seconds, by the
        upstream description). ``mode`` and ``link`` are plain texts, so that a
        new value does not break the reading. The pairing key is in ``key`` only
        while ``mode`` is ``"remote"``, the key is not empty and
        ``include_secrets`` is ``True``. It is a ``SecretStr``, which shows a
        mask in ``repr``, ``str`` and the dumps, and ``get_secret_value()`` is
        the deliberate way to the text. The key is never part of a log record or
        of the message of an error.

        ``include_secrets`` can only be given by keyword, and must be a ``bool``,
        or ``ValueError`` is raised before anything is sent, with a message that
        names the argument and shows no value. With ``False`` there is no query.
        With ``True`` the query is ``secrets=1``, and the INFO log of httpx
        writes the whole URL with it. That shows that the key was asked for,
        never the key. The clock may take any ``secrets`` parameter as a yes, so
        ``secrets=0`` is never sent.

        The request for the secrets is answered with 403 if it comes from the
        page of another site, which was seen on awtrix-linux, so
        ``ForbiddenError`` is raised for that. The library sends no ``Origin``
        header, so it is not expected in normal use. ``AuthenticationError`` is
        raised for a wrong login, and a busy clock (503) is asked again. An
        answer that is not a JSON object, or that lacks ``mode``, ``host``,
        ``link`` or ``offers``, or holds a value of another type, raises
        ``InvalidResponseError`` with a message that shows no value. The
        platform must be an ``esp32``, an ``esp32s3`` or ``linux``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known is let through. No capability flag is
        needed. The capabilities are read once and cached.

        Seen on awtrix-linux: ``mode`` ``"off"`` with an empty ``host`` and
        ``link`` ``"off"`` before a pairing, and ``"remote"`` with ``"notFound"``
        for a host that does not resolve and ``"down"`` for one that refuses the
        connection, once the clock had been restarted. Until the restart the
        link stayed ``"off"``; by the upstream description the link is made at
        the start. ``offers`` was empty in every state. The values
        ``"resolving"`` and ``"up"`` and a non-empty ``offers`` are the upstream
        description and were not seen. Nothing was seen on an ESP32 or a TC002.
        The name of this resource is not the field ``script_host`` of
        ``SystemConfig``, which holds the address that is set.
        """
        return await self._client._send(
            get_script_host(include_secrets=include_secrets)
        )
