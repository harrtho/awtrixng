"""The ``script_host`` methods of the clients."""

from typing import TYPE_CHECKING

from pydantic import SecretStr

from awtrixng._requests.script_host import act_script_host, get_script_host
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

    def act(self, key: SecretStr | str, act: str, /, **fields: object) -> None:
        """Act for the scripts of the script host that the clock is paired with.

        EXPERIMENTAL and low level: the route follows the upstream description
        and may still change, and the library only sends what it is given. The
        ``POST`` body is the JSON object ``{"act": act, ...fields}``, ``act``
        first and the fields behind it in the order they were given, and the
        clock decides which acts and fields it knows. By the upstream
        description they are ``sound`` (``script``, ``action`` and ``sound``),
        ``notify`` (``script`` and ``notification``), ``next`` and ``previous``,
        ``show`` (``app``), ``hold`` (``hold``), ``restart`` (``app``), ``press``
        (``app`` and ``button`` of 0 to 2) and ``endSession`` (``id``). Nothing is
        checked of them beyond what the request needs, so a value that is wrong
        is answered by the clock. The result is ``None``.

        ``key`` is the pairing key of the script host, a ``str`` or a
        ``SecretStr``, and ``act`` the name of the action. Both can only be
        given by position, so that every keyword is a field of the body, and a
        field cannot be called ``act`` or ``key``. The key is the only
        authentication of the request: it is sent as ``Authorization: Bearer
        <key>`` in place of the login of the client, which is not sent with it.
        It is read once for the request and kept nowhere: it is not part of
        the body, an attribute, a ``repr``, a log record, or the message,
        cause or context of an error. The key can be read with
        ``status(include_secrets=True)``.

        ``TypeError`` is raised for a ``key`` that is neither a ``str`` nor a
        ``SecretStr`` and an ``act`` that is no ``str``. ``ValueError`` is raised
        for an empty key, a key with a character other than visible ASCII (no
        space, line break or NUL), an empty ``act`` and a value that cannot be
        written as JSON, with a message that names the argument and never the
        value. Nothing is sent then.

        The platform of the clock must be an ``esp32``, an ``esp32s3`` or
        ``linux``, otherwise ``UnsupportedFeatureError`` is raised before the
        request is sent, and a platform that is not known is let through. No
        capability flag is needed. Before the first action the library reads
        the capabilities of the clock once, and caches them, with the login of
        the client and not with the key. A caller that has only the pairing key
        and a clock with a login therefore gets ``AuthenticationError`` from that
        read, before the action.

        A busy clock (503) is asked again. By the upstream description the route
        exists only while the clock is paired and its link to the host is
        running, and it takes only the key, no login. These answers were seen on
        awtrix-linux: 401 (``AuthenticationError``) for a missing, wrong,
        shorter or differently written key (another case of the scheme or of the
        key, two spaces), for a ``Basic`` login, and for two ``Authorization``
        headers; 404 (``NotFoundError``) while the clock was not paired, and
        until the program was restarted after the pairing; 405 for any other
        method with the right key (401 without a key); 400 (``BadRequestError``)
        for a body that is no JSON; 422 (``InvalidValueError``) for an ``act``
        that is missing, empty, not a text or not known, for a missing or wrong
        field, and for an ``action`` that is not known, with the name of the
        field in ``field``; 404 for ``show`` of an app that does not exist and
        for ``endSession`` of an id that does not exist; 200 for ``restart`` and
        ``press`` of an app that does not exist, which by the firmware source do
        nothing unless the app is the one that is shown. ``notify`` can also
        answer 400, 413, 422 and 507 by the firmware source, which the probes
        did not all reach. Unknown extra top-level fields of ``next`` were
        ignored, while an unknown field inside the ``sound`` object was refused
        with 422 and the name of the field in ``field``. The effect of an action
        on the display was not read back. Nothing was seen on an ESP32 or a
        TC002.
        """
        return self._client._send(act_script_host(key, act, fields))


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

    async def act(self, key: SecretStr | str, act: str, /, **fields: object) -> None:
        """Act for the scripts of the script host that the clock is paired with.

        EXPERIMENTAL and low level: the route follows the upstream description
        and may still change, and the library only sends what it is given. The
        ``POST`` body is the JSON object ``{"act": act, ...fields}``, ``act``
        first and the fields behind it in the order they were given, and the
        clock decides which acts and fields it knows. By the upstream
        description they are ``sound`` (``script``, ``action`` and ``sound``),
        ``notify`` (``script`` and ``notification``), ``next`` and ``previous``,
        ``show`` (``app``), ``hold`` (``hold``), ``restart`` (``app``), ``press``
        (``app`` and ``button`` of 0 to 2) and ``endSession`` (``id``). Nothing is
        checked of them beyond what the request needs, so a value that is wrong
        is answered by the clock. The result is ``None``.

        ``key`` is the pairing key of the script host, a ``str`` or a
        ``SecretStr``, and ``act`` the name of the action. Both can only be
        given by position, so that every keyword is a field of the body, and a
        field cannot be called ``act`` or ``key``. The key is the only
        authentication of the request: it is sent as ``Authorization: Bearer
        <key>`` in place of the login of the client, which is not sent with it.
        It is read once for the request and kept nowhere: it is not part of
        the body, an attribute, a ``repr``, a log record, or the message,
        cause or context of an error. The key can be read with
        ``status(include_secrets=True)``.

        ``TypeError`` is raised for a ``key`` that is neither a ``str`` nor a
        ``SecretStr`` and an ``act`` that is no ``str``. ``ValueError`` is raised
        for an empty key, a key with a character other than visible ASCII (no
        space, line break or NUL), an empty ``act`` and a value that cannot be
        written as JSON, with a message that names the argument and never the
        value. Nothing is sent then.

        The platform of the clock must be an ``esp32``, an ``esp32s3`` or
        ``linux``, otherwise ``UnsupportedFeatureError`` is raised before the
        request is sent, and a platform that is not known is let through. No
        capability flag is needed. Before the first action the library reads
        the capabilities of the clock once, and caches them, with the login of
        the client and not with the key. A caller that has only the pairing key
        and a clock with a login therefore gets ``AuthenticationError`` from that
        read, before the action.

        A busy clock (503) is asked again. By the upstream description the route
        exists only while the clock is paired and its link to the host is
        running, and it takes only the key, no login. These answers were seen on
        awtrix-linux: 401 (``AuthenticationError``) for a missing, wrong,
        shorter or differently written key (another case of the scheme or of the
        key, two spaces), for a ``Basic`` login, and for two ``Authorization``
        headers; 404 (``NotFoundError``) while the clock was not paired, and
        until the program was restarted after the pairing; 405 for any other
        method with the right key (401 without a key); 400 (``BadRequestError``)
        for a body that is no JSON; 422 (``InvalidValueError``) for an ``act``
        that is missing, empty, not a text or not known, for a missing or wrong
        field, and for an ``action`` that is not known, with the name of the
        field in ``field``; 404 for ``show`` of an app that does not exist and
        for ``endSession`` of an id that does not exist; 200 for ``restart`` and
        ``press`` of an app that does not exist, which by the firmware source do
        nothing unless the app is the one that is shown. ``notify`` can also
        answer 400, 413, 422 and 507 by the firmware source, which the probes
        did not all reach. Unknown extra top-level fields of ``next`` were
        ignored, while an unknown field inside the ``sound`` object was refused
        with 422 and the name of the field in ``field``. The effect of an action
        on the display was not read back. Nothing was seen on an ESP32 or a
        TC002.
        """
        return await self._client._send(act_script_host(key, act, fields))
