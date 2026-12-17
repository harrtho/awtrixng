"""The ``gamepad`` methods of the clients."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager, suppress
from typing import TYPE_CHECKING

import httpx

from awtrixng._requests.gamepad import (
    forget_gamepad,
    get_gamepad,
    pair_gamepad,
    start_remote_gamepad,
    stop_remote_gamepad,
)
from awtrixng.exceptions import AwtrixError, NotFoundError
from awtrixng.models.gamepad import GamepadRemoteSession, GamepadState
from awtrixng.virtual_gamepad import (
    AsyncGamepadSender,
    AsyncGamepadSession,
    GamepadSender,
    GamepadSession,
    _check_interval,
    _check_keepalive,
)

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


def _check_port(port: object) -> int | None:
    """Return the port that overrides the one of the answer, or None."""
    if port is None:
        return None
    if type(port) is not int:
        raise ValueError(f"port must be an int or None, not {type(port).__name__}")
    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535")
    return port


def _clock_host(base_url: str) -> str:
    """Return the host of a client, to which the datagrams of a session go."""
    return httpx.URL(base_url).host


class GamepadResource:
    """The gamepads of the clock. Use it as ``client.gamepad``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> GamepadState:
        """Read the state of the gamepads of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadState``. ``devices`` lists the slots for
        Bluetooth controllers, and ``remotes`` the phones that play through the
        clock. The names and addresses of controllers identify devices of
        people, so an answer that cannot be read raises ``InvalidResponseError``
        with a message that shows no value.

        The clock must report the capability flag ``gamepad``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``gamepad`` and ``gamepadRemote``
        and no ``ble``: two devices that are ``"unpaired"``, with an empty name
        and address and a ``player`` of ``None``, and an empty list of remotes.
        A phone that connects is listed as a remote for about a second after its
        last datagram. The states ``"pairing"``, ``"waiting"``,
        ``"connecting"`` and ``"ready"``, and a controller with a name, an
        address and a player, are the upstream description and were not seen.
        Nothing was seen on a TC002 or with a real controller.
        """
        return self._client._send(get_gamepad())

    def pair(self) -> int:
        """Start the search for a Bluetooth controller and return its slot.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The return value is the number of the slot, 1 or 2, in which the
        controller will appear in ``state()`` once it is found. By the upstream
        description the clock searches for one minute, and a second call during
        that time returns the same slot. An answer without a slot, or with a
        slot that is not 1 or 2, raises ``InvalidResponseError`` with a message
        that shows no value.

        The clock must report the capability flags ``gamepad`` and ``ble``,
        otherwise ``UnsupportedFeatureError`` is raised before the request is
        sent. No platform is named. By the upstream description ``ConflictError``
        with the code ``gamepadsFull`` is raised when both slots are taken, and
        ``UnavailableError`` when Bluetooth is not running; neither is asked
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (``serviceBusy``) is asked again.

        awtrix-linux reports no ``ble`` without Bluetooth, so the call raises
        ``UnsupportedFeatureError`` there. Without ``ble`` its router answered
        404 ``unknown route`` to the route, and with the flag forced on by a
        transport in an integration test the library raised ``NotFoundError``;
        by the upstream description the route exists only with ``ble``. A
        search, a slot, the 409 and the 503 are the upstream description and
        were not seen. Nothing was seen on a TC002 or with a real controller.
        """
        return self._client._send(pair_gamepad())

    def forget(self, slot: int) -> None:
        """Forget the controller in a slot, 1 or 2.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``slot`` must be an ``int`` that is 1 or 2, and no ``bool``, otherwise
        ``ValueError`` is raised before anything is sent, with a message that
        shows no value. Nothing is checked beforehand: by the upstream
        description a slot that holds no controller is answered with success as
        well, and nothing is returned.

        The clock must report the capability flags ``gamepad`` and ``ble``,
        otherwise ``UnsupportedFeatureError`` is raised before the request is
        sent. No platform is named. ``AuthenticationError`` is raised for a wrong
        login, ``UnavailableError`` is not asked again, and a busy clock
        (``serviceBusy``) is asked again.

        awtrix-linux reports no ``ble`` without Bluetooth, so the call raises
        ``UnsupportedFeatureError`` there. Without ``ble`` its router answered
        404 ``unknown route`` to the route for the slots 1 and 2, and for other
        ids, and with the flag forced on by a transport in an integration test
        the library raised ``NotFoundError``; by the upstream description the
        route exists only with ``ble``. That a controller is forgotten, and the
        answer for an empty slot, are the upstream description and were not
        seen. Nothing was seen on a TC002 or with a real controller.
        """
        return self._client._send(forget_gamepad(slot))

    def start_remote(
        self, name: str | None = None, player: int | None = None
    ) -> GamepadRemoteSession:
        """Open a session for a phone that plays through the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadRemoteSession``: the UDP ``port`` to which the
        controls are sent, the ``token`` that authenticates them, the ``player``
        and the number of the ``session``. The ``token`` is a secret. It is the
        only authentication of the datagrams, and by the upstream description it
        travels in clear over the network, so it must not be written to a log
        or shown. It is a ``SecretStr``, never part of an error, of ``repr`` or
        of a log record of this library, and ``get_secret_value()`` is the way to
        it. The call sends no datagram: the controls are sent by the caller.

        ``name`` is ``None`` or a ``str`` of at most 32 characters, counted as
        code points, and by the upstream description the clock calls a phone
        without a name ``Phone``. ``player`` is ``None``, 1 or 2, and no ``bool``;
        without it the clock picks a free player. By the upstream description a
        phone that asks for a player that another phone plays takes it over, and
        the token of the other phone stops working without a message. A wrong
        ``name`` or ``player`` raises ``ValueError`` before anything is sent, with
        a message that shows no value.

        The clock must report the capability flag ``gamepadRemote``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login, a
        busy clock (``serviceBusy``) is asked again, and by the upstream
        description 503 ``unavailable`` (``UnavailableError``), which says that no
        token could be made or the socket would not open, is not.

        Seen on awtrix-linux, which reports ``gamepadRemote`` while the scripting
        is on: the answer holds the port 4214 (the port inside the container),
        a token of 32 hexadecimal digits, the player and the session. A
        call without a body and a call with ``{}`` were answered alike. Names of
        32 characters were taken, also with letters that are no ASCII and with
        characters that need four bytes, and 33 were answered with 400
        ``invalidName``. A player that is not 1 or 2, also ``"1"``, ``1.0``
        and ``true``, was answered with 400 ``invalidPlayer``. Without a name the
        phone was listed as ``Phone`` in ``state().remotes``, and the second of two
        phones of the same player was the only one listed. With the scripting off
        the flag was gone and the route answered 404. The 503, a TC002 and the
        effect of a token that is replaced were not seen.
        """
        return self._client._send(start_remote_gamepad(name, player))

    def stop_remote(self, session: int) -> None:
        """End the session of a phone.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``session`` must be an ``int`` between 1 and 4294967295, and no ``bool``,
        otherwise ``ValueError`` is raised before anything is sent, with a message
        that shows no value. Nothing is returned. A session that is unknown or has
        ended is answered with 404 (``NotFoundError``): a session ends by itself
        about a second after the last datagram, so a call after a pause gets the
        404.

        The clock must report the capability flag ``gamepadRemote``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A 404 makes the client read the capabilities again
        once. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (``serviceBusy``) is asked again.

        Seen on awtrix-linux: the first call for a session answered
        ``{"ok":true}``, and the session was no longer listed; a second call
        answered 404 ``notFound`` with the message ``no such session``. A session
        of 0, with a leading zero, of 11 digits, above 4294967295, a text and a
        negative number were answered with the same 404 by the router, for
        other methods as well. A TC002 was not seen.
        """
        return self._client._send(stop_remote_gamepad(session))

    @contextmanager
    def remote(
        self,
        name: str | None = None,
        player: int | None = None,
        *,
        port: int | None = None,
        keepalive: bool = False,
        interval: float = 0.05,
    ) -> Iterator[GamepadSession]:
        """Run a session of a phone, and end it when the block ends.

        EXPERIMENTAL: the routes and the datagram follow the upstream description,
        and may still change.

        Use it as ``with clock.gamepad.remote("Phone", 2) as phone:``. Entering
        calls ``start_remote(name, player)``, resolves the host of this client
        once (IPv4 only) and opens a ``GamepadSender`` to the port of the answer,
        or to ``port`` if it is given, which is needed where a published port
        differs from the one that the clock reports, such as with a container. The
        value is a ``GamepadSession``: ``phone.send(controls)`` and
        ``phone.release()`` send datagrams, and ``phone.info`` is the
        ``GamepadRemoteSession``. The block decides when and how often to send: by the
        upstream description the clock ends a session a second after the last
        datagram, so send whenever the controls change and at least every 100 ms.
        Nothing is sent in the background unless ``keepalive=True``, and UDP gives
        no feedback, so ``state().remotes`` is the way to see whether the clock
        lists the session. With ``keepalive=True`` one daemon thread sends the last
        controls again every ``interval`` seconds, from 0.005 to 0.1 and 0.05 by
        default, so that a block that sends only when the controls change keeps
        the session; it starts with the first ``send``. It also uses sequence
        numbers: at 0.005 seconds the 4294967295 of them last about 248 days. An
        error of the keepalive is raised by the next ``send`` or by the end of the
        block, never swallowed.

        While the keepalive runs, the last controls stay held on the clock for as
        long as the block lives: a program that stalls inside the block leaves a
        button pressed. Call ``release()`` before the end of what the controls
        are for, and leave the block at once; the end of the block stops the
        keepalive and ends the session.

        Leaving the block, also by an exception, closes the sender first, and
        then calls ``stop_remote``. A 404 there is ignored, as a session that
        timed out is gone already; any other error is raised. An error of the
        closing or of ``stop_remote`` replaces an exception that is in flight in
        the block, which stays as its ``__context__``. If the sender cannot be
        made after the session was opened, the session is ended on a best effort
        and the error of the sender is raised. The token is a secret and travels
        in clear; it is never part of an error, of ``repr`` or of a log record of
        this library. ``port`` must be an ``int`` from 1 to 65535 or ``None``,
        ``keepalive`` a ``bool`` and ``interval`` a number from 0.005 to 0.1,
        otherwise ``ValueError`` is raised before anything is sent. The errors of
        ``start_remote`` apply.

        Seen on awtrix-linux, which reports ``gamepadRemote``: the answer names the
        port 4214, and a session that received no datagram was listed for about a
        second. Datagrams every 80 ms kept a session listed, a datagram of
        another token, with a sequence that was not higher, of 31 bytes or with
        another version did not extend it, and it was gone about a second after
        the last valid one. Nothing was seen on a TC002, and what a button or a
        stick does to the player was not seen.
        """
        override = _check_port(port)
        _check_keepalive(keepalive)
        _check_interval(interval)
        info = self.start_remote(name, player)
        try:
            sender = GamepadSender(
                _clock_host(self._client._config.base_url),
                override or info.port,
                info.token,
                keepalive=keepalive,
                interval=interval,
            )
        except BaseException:
            # The session is ended as well as it can be, and the cause is raised.
            with suppress(AwtrixError):
                self.stop_remote(info.session)
            raise
        try:
            yield GamepadSession(info, sender)
        finally:
            try:
                sender.close()
            finally:
                with suppress(NotFoundError):
                    self.stop_remote(info.session)


class AsyncGamepadResource:
    """The gamepads of the clock. Use it as ``client.gamepad``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> GamepadState:
        """Read the state of the gamepads of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadState``. ``devices`` lists the slots for
        Bluetooth controllers, and ``remotes`` the phones that play through the
        clock. The names and addresses of controllers identify devices of
        people, so an answer that cannot be read raises ``InvalidResponseError``
        with a message that shows no value.

        The clock must report the capability flag ``gamepad``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``gamepad`` and ``gamepadRemote``
        and no ``ble``: two devices that are ``"unpaired"``, with an empty name
        and address and a ``player`` of ``None``, and an empty list of remotes.
        A phone that connects is listed as a remote for about a second after its
        last datagram. The states ``"pairing"``, ``"waiting"``,
        ``"connecting"`` and ``"ready"``, and a controller with a name, an
        address and a player, are the upstream description and were not seen.
        Nothing was seen on a TC002 or with a real controller.
        """
        return await self._client._send(get_gamepad())

    async def pair(self) -> int:
        """Start the search for a Bluetooth controller and return its slot.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The return value is the number of the slot, 1 or 2, in which the
        controller will appear in ``state()`` once it is found. By the upstream
        description the clock searches for one minute, and a second call during
        that time returns the same slot. An answer without a slot, or with a
        slot that is not 1 or 2, raises ``InvalidResponseError`` with a message
        that shows no value.

        The clock must report the capability flags ``gamepad`` and ``ble``,
        otherwise ``UnsupportedFeatureError`` is raised before the request is
        sent. No platform is named. By the upstream description ``ConflictError``
        with the code ``gamepadsFull`` is raised when both slots are taken, and
        ``UnavailableError`` when Bluetooth is not running; neither is asked
        again. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (``serviceBusy``) is asked again.

        awtrix-linux reports no ``ble`` without Bluetooth, so the call raises
        ``UnsupportedFeatureError`` there. Without ``ble`` its router answered
        404 ``unknown route`` to the route, and with the flag forced on by a
        transport in an integration test the library raised ``NotFoundError``;
        by the upstream description the route exists only with ``ble``. A
        search, a slot, the 409 and the 503 are the upstream description and
        were not seen. Nothing was seen on a TC002 or with a real controller.
        """
        return await self._client._send(pair_gamepad())

    async def forget(self, slot: int) -> None:
        """Forget the controller in a slot, 1 or 2.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``slot`` must be an ``int`` that is 1 or 2, and no ``bool``, otherwise
        ``ValueError`` is raised before anything is sent, with a message that
        shows no value. Nothing is checked beforehand: by the upstream
        description a slot that holds no controller is answered with success as
        well, and nothing is returned.

        The clock must report the capability flags ``gamepad`` and ``ble``,
        otherwise ``UnsupportedFeatureError`` is raised before the request is
        sent. No platform is named. ``AuthenticationError`` is raised for a wrong
        login, ``UnavailableError`` is not asked again, and a busy clock
        (``serviceBusy``) is asked again.

        awtrix-linux reports no ``ble`` without Bluetooth, so the call raises
        ``UnsupportedFeatureError`` there. Without ``ble`` its router answered
        404 ``unknown route`` to the route for the slots 1 and 2, and for other
        ids, and with the flag forced on by a transport in an integration test
        the library raised ``NotFoundError``; by the upstream description the
        route exists only with ``ble``. That a controller is forgotten, and the
        answer for an empty slot, are the upstream description and were not
        seen. Nothing was seen on a TC002 or with a real controller.
        """
        return await self._client._send(forget_gamepad(slot))

    async def start_remote(
        self, name: str | None = None, player: int | None = None
    ) -> GamepadRemoteSession:
        """Open a session for a phone that plays through the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadRemoteSession``: the UDP ``port`` to which the
        controls are sent, the ``token`` that authenticates them, the ``player``
        and the number of the ``session``. The ``token`` is a secret. It is the
        only authentication of the datagrams, and by the upstream description it
        travels in clear over the network, so it must not be written to a log
        or shown. It is a ``SecretStr``, never part of an error, of ``repr`` or
        of a log record of this library, and ``get_secret_value()`` is the way to
        it. The call sends no datagram: the controls are sent by the caller.

        ``name`` is ``None`` or a ``str`` of at most 32 characters, counted as
        code points, and by the upstream description the clock calls a phone
        without a name ``Phone``. ``player`` is ``None``, 1 or 2, and no ``bool``;
        without it the clock picks a free player. By the upstream description a
        phone that asks for a player that another phone plays takes it over, and
        the token of the other phone stops working without a message. A wrong
        ``name`` or ``player`` raises ``ValueError`` before anything is sent, with
        a message that shows no value.

        The clock must report the capability flag ``gamepadRemote``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login, a
        busy clock (``serviceBusy``) is asked again, and by the upstream
        description 503 ``unavailable`` (``UnavailableError``), which says that no
        token could be made or the socket would not open, is not.

        Seen on awtrix-linux, which reports ``gamepadRemote`` while the scripting
        is on: the answer holds the port 4214 (the port inside the container),
        a token of 32 hexadecimal digits, the player and the session. A
        call without a body and a call with ``{}`` were answered alike. Names of
        32 characters were taken, also with letters that are no ASCII and with
        characters that need four bytes, and 33 were answered with 400
        ``invalidName``. A player that is not 1 or 2, also ``"1"``, ``1.0``
        and ``true``, was answered with 400 ``invalidPlayer``. Without a name the
        phone was listed as ``Phone`` in ``state().remotes``, and the second of two
        phones of the same player was the only one listed. With the scripting off
        the flag was gone and the route answered 404. The 503, a TC002 and the
        effect of a token that is replaced were not seen.
        """
        return await self._client._send(start_remote_gamepad(name, player))

    async def stop_remote(self, session: int) -> None:
        """End the session of a phone.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``session`` must be an ``int`` between 1 and 4294967295, and no ``bool``,
        otherwise ``ValueError`` is raised before anything is sent, with a message
        that shows no value. Nothing is returned. A session that is unknown or has
        ended is answered with 404 (``NotFoundError``): a session ends by itself
        about a second after the last datagram, so a call after a pause gets the
        404.

        The clock must report the capability flag ``gamepadRemote``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A 404 makes the client read the capabilities again
        once. ``AuthenticationError`` is raised for a wrong login, and a busy
        clock (``serviceBusy``) is asked again.

        Seen on awtrix-linux: the first call for a session answered
        ``{"ok":true}``, and the session was no longer listed; a second call
        answered 404 ``notFound`` with the message ``no such session``. A session
        of 0, with a leading zero, of 11 digits, above 4294967295, a text and a
        negative number were answered with the same 404 by the router, for
        other methods as well. A TC002 was not seen.
        """
        return await self._client._send(stop_remote_gamepad(session))

    @asynccontextmanager
    async def remote(
        self,
        name: str | None = None,
        player: int | None = None,
        *,
        port: int | None = None,
        keepalive: bool = False,
        interval: float = 0.05,
    ) -> AsyncIterator[AsyncGamepadSession]:
        """Run a session of a phone, and end it when the block ends.

        EXPERIMENTAL: the routes and the datagram follow the upstream description,
        and may still change.

        Use it as ``async with clock.gamepad.remote("Phone", 2) as phone:``.
        Entering calls ``start_remote(name, player)``, resolves the host of this
        client once through the event loop (IPv4 only) and opens an
        ``AsyncGamepadSender`` to the port of the answer, or to ``port`` if it is
        given, which is needed where a published port differs from the one that
        the clock reports, such as with a container. The value is an
        ``AsyncGamepadSession``: ``await phone.send(controls)`` and
        ``await phone.release()`` send datagrams, and ``phone.info`` is the
        ``GamepadRemoteSession``. The block decides when and how often to send: by the
        upstream description the clock ends a session a second after the last
        datagram, so send whenever the controls change and at least every 100 ms.
        Nothing is sent in the background unless ``keepalive=True``, and UDP gives
        no feedback, so ``state().remotes`` is the way to see whether the clock
        lists the session. With ``keepalive=True`` one ``asyncio.Task`` sends the last
        controls again every ``interval`` seconds, from 0.005 to 0.1 and 0.05 by
        default, so that a block that sends only when the controls change keeps
        the session; it starts with the first ``send``. It also uses sequence
        numbers: at 0.005 seconds the 4294967295 of them last about 248 days. An
        error of the keepalive is raised by the next ``send`` or by the end of the
        block, never swallowed.

        While the keepalive runs, the last controls stay held on the clock for as
        long as the block lives: a program that stalls inside the block leaves a
        button pressed. Call ``release()`` before the end of what the controls
        are for, and leave the block at once; the end of the block stops the
        keepalive and ends the session.

        Leaving the block, also by an exception, closes the sender first, and
        then calls ``stop_remote``. A 404 there is ignored, as a session that
        timed out is gone already; any other error is raised. An error of the
        closing or of ``stop_remote`` replaces an exception that is in flight in
        the block, which stays as its ``__context__``. If the sender cannot be
        made after the session was opened, the session is ended on a best effort
        and the error of the sender is raised. The token is a secret and travels
        in clear; it is never part of an error, of ``repr`` or of a log record of
        this library. ``port`` must be an ``int`` from 1 to 65535 or ``None``,
        ``keepalive`` a ``bool`` and ``interval`` a number from 0.005 to 0.1,
        otherwise ``ValueError`` is raised before anything is sent. The errors of
        ``start_remote`` apply.

        Seen on awtrix-linux, which reports ``gamepadRemote``: the answer names the
        port 4214, and a session that received no datagram was listed for about a
        second. Datagrams every 80 ms kept a session listed, a datagram of
        another token, with a sequence that was not higher, of 31 bytes or with
        another version did not extend it, and it was gone about a second after
        the last valid one. Nothing was seen on a TC002, and what a button or a
        stick does to the player was not seen.
        """
        override = _check_port(port)
        _check_keepalive(keepalive)
        _check_interval(interval)
        info = await self.start_remote(name, player)
        sender: AsyncGamepadSender | None = None
        try:
            sender = AsyncGamepadSender(
                _clock_host(self._client._config.base_url),
                override or info.port,
                info.token,
                keepalive=keepalive,
                interval=interval,
            )
            await sender.open()
        except BaseException:
            if sender is not None:
                await sender.close()
            with suppress(AwtrixError):
                await self.stop_remote(info.session)
            raise
        try:
            yield AsyncGamepadSession(info, sender)
        finally:
            try:
                await sender.close()
            finally:
                with suppress(NotFoundError):
                    await self.stop_remote(info.session)
