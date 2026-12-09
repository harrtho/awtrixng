"""The ``settings`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.settings import get_settings, reset_settings, update_settings
from awtrixng.models.settings import Settings
from awtrixng.models.settings_update import SettingsUpdate

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class SettingsResource:
    """The settings of the clock. Use it as ``client.settings``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self) -> Settings:
        """Read all settings of the clock.

        A clock answers only with the keys that it has, so a field of
        ``Settings`` is ``None`` if its key was not sent. ``model_fields_set``
        tells that apart from a ``null`` that was sent. Test a switch with
        ``is True`` or ``is False``, as ``None`` is neither. awtrix-linux sent
        all 46 keys that the model knows, with ``null`` for each color that was
        not set, and it answered the same for every request, whatever query or
        body came with it. It answered ``GET`` and ``PATCH`` on the route and
        refused ``HEAD`` with 405.

        Only this one request is sent, and the capabilities are not asked for.
        ``ForbiddenError`` is raised while the clock is in setup mode, which
        the upstream description gives for the routes of the settings and which
        was not seen on a clock. An answer that is not a JSON object, or that
        holds a value that cannot be read as the type of its field, raises
        ``InvalidResponseError``. The parsing is lax and converts some values: a
        switch sent as ``"yes"`` or ``1`` reads ``True``.
        Unknown keys stay in ``model_extra``.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(get_settings())

    def update(self, update: SettingsUpdate) -> Settings:
        """Change settings of the clock, and return all settings from the answer.

        ``update`` is a ``SettingsUpdate`` that holds the settings to change.
        The ones that are left out keep their value, also those inside of
        ``scroll`` and of a weekday bar, which are merged. The idiom for a
        change of what the clock has is ``settings = client.settings.get()``,
        a change of ``settings.to_update()``, and this call with it.

        The clock checks every key before it applies one, so it is all or
        nothing: if one value is wrong, it answers 422 and changes nothing, and
        ``InvalidValueError.field`` names the first wrong key in the order of the
        body, such as ``scroll.speed`` or ``weekdayBar.weekendDays``. An unknown
        key is answered with 422 too. By the upstream description, so is a key
        that the platform of the clock does not have, such as ``clockFace`` for
        an ESP32 clock, which was not seen on a hardware clock. The library
        sends no request for the capabilities first and checks no range, apart
        from the two numbers that ``SettingsUpdate`` names. awtrix-linux
        refused a number out of range, a decimal or a ``bool`` for a whole
        number, and a word that it did not know. It answered with 200 and read
        back the old value for ``null`` in ``scroll``, ``weekdayBar`` and
        ``dateWeekdayBar``, which cannot be sent here.

        The answer is a ``Settings`` of all the settings, as ``get`` returns
        them, and the answer of awtrix-linux was the same as a read after the
        change. It holds only the keys that the clock has. ``gamma`` is a
        32-bit float there, so ``1.9`` came back as ``1.899999976``. Whether the
        answer holds the settings is not checked here, as for ``get``: an answer
        that is not a JSON object, or that holds a value that cannot be read as
        the type of its field, raises ``InvalidResponseError``.

        The changes are kept: on awtrix-linux, they were saved a few seconds
        later and were still there after a restart. By the upstream
        description, the route has no 507 answer. If one comes, it raises
        ``NotPersistedError`` for "applied, not saved yet" and otherwise
        ``InsufficientStorageError``, as for any request. With a data folder
        that could not be written to, awtrix-linux answered 200 all the same
        and lost the change with the next restart, so a 200 is no proof that it
        was saved. The upstream description gives no 403 for this route. It lists
        the routes that are allowed in setup mode and refuses all others, so a
        ``ForbiddenError`` in setup mode is an inference from that rule, which
        was not seen on a clock. ``AuthenticationError`` is raised for a 401,
        and an answer of 503 is retried and then raises ``DeviceBusyError``.

        ``ValueError`` is raised, and nothing is sent, for an ``update`` that is
        no ``SettingsUpdate``, for one that sets nothing, and for a ``scroll``
        or a weekday bar that sets nothing, although awtrix-linux took such an
        update as a change of nothing. The messages name fields and never
        values. The update is not changed, and the body is made when the method
        is called, so a later change is not seen.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(update_settings(update))

    def reset(self, *, confirm: bool = False) -> None:
        """Reset all settings of the clock to their defaults, and restart it.

        Nothing is sent unless ``confirm`` is ``True`` itself: ``1``, ``"yes"``
        and ``None`` do not confirm, and ``ConfirmationRequiredError`` is
        raised, with a message that names the action and ``confirm=True``.
        ``confirm`` can only be given by keyword.

        The clock answers before it restarts, so the call returns ``None`` when
        it has answered, and nothing is waited for: a call that follows at once
        can fail with ``ConnectionFailed`` until the clock is back, or with
        ``InvalidResponseError``, which was seen with the synchronous client
        only, and the library does not hide that. The cached
        capabilities are dropped once the request has been sent, also if it
        failed, and are fetched again with the next call that needs them. An
        answer that does not say ``{"ok":true}`` raises ``InvalidResponseError``.
        ``AuthenticationError`` is raised for a 401, and an answer of 503 is
        retried and then raises ``DeviceBusyError``.

        By the upstream description, the configuration of the system, such as
        Wi-Fi and MQTT, stays as it is. On awtrix-linux, the settings read back
        as those of a new clock, with brightness, colors, scrolling and the
        weekday bars at their defaults, while the system configuration, the
        scripts and the lists of the order and of the switched-off apps were
        kept, and a pushed app, which is only in memory, was gone after the
        restart. It answered 200 with ``{"ok":true}`` for a request without a
        body, and with a JSON body, a query, a text body, an Authorization
        header or a broken JSON body, and the library sends none of these. With
        a data folder that could not be written to, it answered 200 and
        restarted all the same, but the saved settings were not reset, so a 200
        is no proof that they were.

        Nothing here was seen on a hardware clock.
        """
        self._client._send(reset_settings(confirm=confirm))


class AsyncSettingsResource:
    """The settings of the clock. Use it as ``client.settings``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self) -> Settings:
        """Read all settings of the clock.

        A clock answers only with the keys that it has, so a field of
        ``Settings`` is ``None`` if its key was not sent. ``model_fields_set``
        tells that apart from a ``null`` that was sent. Test a switch with
        ``is True`` or ``is False``, as ``None`` is neither. awtrix-linux sent
        all 46 keys that the model knows, with ``null`` for each color that was
        not set, and it answered the same for every request, whatever query or
        body came with it. It answered ``GET`` and ``PATCH`` on the route and
        refused ``HEAD`` with 405.

        Only this one request is sent, and the capabilities are not asked for.
        ``ForbiddenError`` is raised while the clock is in setup mode, which
        the upstream description gives for the routes of the settings and which
        was not seen on a clock. An answer that is not a JSON object, or that
        holds a value that cannot be read as the type of its field, raises
        ``InvalidResponseError``. The parsing is lax and converts some values: a
        switch sent as ``"yes"`` or ``1`` reads ``True``.
        Unknown keys stay in ``model_extra``.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(get_settings())

    async def update(self, update: SettingsUpdate) -> Settings:
        """Change settings of the clock, and return all settings from the answer.

        ``update`` is a ``SettingsUpdate`` that holds the settings to change.
        The ones that are left out keep their value, also those inside of
        ``scroll`` and of a weekday bar, which are merged. The idiom for a
        change of what the clock has is ``settings = client.settings.get()``,
        a change of ``settings.to_update()``, and this call with it.

        The clock checks every key before it applies one, so it is all or
        nothing: if one value is wrong, it answers 422 and changes nothing, and
        ``InvalidValueError.field`` names the first wrong key in the order of the
        body, such as ``scroll.speed`` or ``weekdayBar.weekendDays``. An unknown
        key is answered with 422 too. By the upstream description, so is a key
        that the platform of the clock does not have, such as ``clockFace`` for
        an ESP32 clock, which was not seen on a hardware clock. The library
        sends no request for the capabilities first and checks no range, apart
        from the two numbers that ``SettingsUpdate`` names. awtrix-linux
        refused a number out of range, a decimal or a ``bool`` for a whole
        number, and a word that it did not know. It answered with 200 and read
        back the old value for ``null`` in ``scroll``, ``weekdayBar`` and
        ``dateWeekdayBar``, which cannot be sent here.

        The answer is a ``Settings`` of all the settings, as ``get`` returns
        them, and the answer of awtrix-linux was the same as a read after the
        change. It holds only the keys that the clock has. ``gamma`` is a
        32-bit float there, so ``1.9`` came back as ``1.899999976``. Whether the
        answer holds the settings is not checked here, as for ``get``: an answer
        that is not a JSON object, or that holds a value that cannot be read as
        the type of its field, raises ``InvalidResponseError``.

        The changes are kept: on awtrix-linux, they were saved a few seconds
        later and were still there after a restart. By the upstream
        description, the route has no 507 answer. If one comes, it raises
        ``NotPersistedError`` for "applied, not saved yet" and otherwise
        ``InsufficientStorageError``, as for any request. With a data folder
        that could not be written to, awtrix-linux answered 200 all the same
        and lost the change with the next restart, so a 200 is no proof that it
        was saved. The upstream description gives no 403 for this route. It lists
        the routes that are allowed in setup mode and refuses all others, so a
        ``ForbiddenError`` in setup mode is an inference from that rule, which
        was not seen on a clock. ``AuthenticationError`` is raised for a 401,
        and an answer of 503 is retried and then raises ``DeviceBusyError``.

        ``ValueError`` is raised, and nothing is sent, for an ``update`` that is
        no ``SettingsUpdate``, for one that sets nothing, and for a ``scroll``
        or a weekday bar that sets nothing, although awtrix-linux took such an
        update as a change of nothing. The messages name fields and never
        values. The update is not changed, and the body is made when the method
        is called, so a later change is not seen.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(update_settings(update))

    async def reset(self, *, confirm: bool = False) -> None:
        """Reset all settings of the clock to their defaults, and restart it.

        Nothing is sent unless ``confirm`` is ``True`` itself: ``1``, ``"yes"``
        and ``None`` do not confirm, and ``ConfirmationRequiredError`` is
        raised, with a message that names the action and ``confirm=True``.
        ``confirm`` can only be given by keyword.

        The clock answers before it restarts, so the call returns ``None`` when
        it has answered, and nothing is waited for: a call that follows at once
        can fail with ``ConnectionFailed`` until the clock is back, or with
        ``InvalidResponseError``, which was seen with the synchronous client
        only, and the library does not hide that. The cached
        capabilities are dropped once the request has been sent, also if it
        failed, and are fetched again with the next call that needs them. An
        answer that does not say ``{"ok":true}`` raises ``InvalidResponseError``.
        ``AuthenticationError`` is raised for a 401, and an answer of 503 is
        retried and then raises ``DeviceBusyError``.

        By the upstream description, the configuration of the system, such as
        Wi-Fi and MQTT, stays as it is. On awtrix-linux, the settings read back
        as those of a new clock, with brightness, colors, scrolling and the
        weekday bars at their defaults, while the system configuration, the
        scripts and the lists of the order and of the switched-off apps were
        kept, and a pushed app, which is only in memory, was gone after the
        restart. It answered 200 with ``{"ok":true}`` for a request without a
        body, and with a JSON body, a query, a text body, an Authorization
        header or a broken JSON body, and the library sends none of these. With
        a data folder that could not be written to, it answered 200 and
        restarted all the same, but the saved settings were not reset, so a 200
        is no proof that they were.

        Nothing here was seen on a hardware clock.
        """
        await self._client._send(reset_settings(confirm=confirm))
