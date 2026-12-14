"""The ``maintenance`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.maintenance import factory_reset_device

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class MaintenanceResource:
    """Maintenance of the clock. Use it as ``client.maintenance``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def factory_reset(self, *, confirm: bool = False) -> None:
        """Reset the clock to its factory state, which cannot be undone.

        Nothing is sent unless ``confirm`` is ``True`` itself: ``1``, ``"yes"``
        and ``None`` do not confirm, and ``ConfirmationRequiredError`` is
        raised, with a message that names the action and ``confirm=True``.
        ``confirm`` can only be given by keyword. There is no second question
        and no way back.

        By the upstream description, the settings, the system configuration with
        the Wi-Fi details, all files (icons, melodies, palettes, scripts and, on an
        ESP32-S3 and a TC002, MP3 files) and the wiring of the panel are erased, and the clock then starts
        in its setup mode with a hotspot of its own, off the network and not at
        its old address. That was not seen on a clock. On awtrix-linux, the files
        in the data folder were removed, and the empty folders ``ICONS``,
        ``MELODIES``, ``PALETTES`` and ``SCRIPTS`` remained, with a new identity
        file. The settings, the system configuration, the login, the stations,
        the order of the apps, the files and the scripts were back at those of a
        new clock, pushed apps were gone, and the program restarted within about
        a quarter of a second at the same address, with no hotspot.

        The clock answers before it erases, so the call returns ``None`` when it
        has answered, and nothing is waited for: ``device.wait_until_online`` is
        no follow-up for a clock that leaves the network. A call that follows at
        once can fail with ``ConnectionFailed``, or with ``InvalidResponseError``
        (seen with the synchronous client only), and a connection that is lost
        during the call raises the usual error while the clock may have been
        reset. The library does not hide that and does not retry it. The cached
        capabilities are dropped once the request has been sent, also if it
        failed, and are fetched again with the next call that needs them. An
        answer that does not say ``{"ok":true}`` raises ``InvalidResponseError``.
        ``AuthenticationError`` is raised for a 401, ``ForbiddenError`` for a
        403, and an answer of 503 is retried and then raises ``DeviceBusyError``.

        On awtrix-linux, the route answered 405 for GET, PUT, PATCH, DELETE and
        HEAD, 204 for OPTIONS, 401 without the login or with a wrong one, and 403
        with the code ``forbiddenOrigin`` for a foreign ``Origin``. It answered
        200 with ``{"ok":true}`` and carried the reset out for a JSON body, a
        text body, a broken JSON body, a query and a percent-encoded path, so
        none of these stops it. With a data folder that could not be written to,
        it answered 200 and restarted all the same, but the system configuration
        and the identity file in that folder were kept, so a 200 is no proof
        that everything was erased. The library sends no body and no query.

        Nothing here was seen on a hardware clock.
        """
        self._client._send(factory_reset_device(confirm=confirm))


class AsyncMaintenanceResource:
    """Maintenance of the clock. Use it as ``client.maintenance``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def factory_reset(self, *, confirm: bool = False) -> None:
        """Reset the clock to its factory state, which cannot be undone.

        Nothing is sent unless ``confirm`` is ``True`` itself: ``1``, ``"yes"``
        and ``None`` do not confirm, and ``ConfirmationRequiredError`` is
        raised, with a message that names the action and ``confirm=True``.
        ``confirm`` can only be given by keyword. There is no second question
        and no way back.

        By the upstream description, the settings, the system configuration with
        the Wi-Fi details, all files (icons, melodies, palettes, scripts and, on an
        ESP32-S3 and a TC002, MP3 files) and the wiring of the panel are erased, and the clock then starts
        in its setup mode with a hotspot of its own, off the network and not at
        its old address. That was not seen on a clock. On awtrix-linux, the files
        in the data folder were removed, and the empty folders ``ICONS``,
        ``MELODIES``, ``PALETTES`` and ``SCRIPTS`` remained, with a new identity
        file. The settings, the system configuration, the login, the stations,
        the order of the apps, the files and the scripts were back at those of a
        new clock, pushed apps were gone, and the program restarted within about
        a quarter of a second at the same address, with no hotspot.

        The clock answers before it erases, so the call returns ``None`` when it
        has answered, and nothing is waited for: ``device.wait_until_online`` is
        no follow-up for a clock that leaves the network. A call that follows at
        once can fail with ``ConnectionFailed``, or with ``InvalidResponseError``
        (seen with the synchronous client only), and a connection that is lost
        during the call raises the usual error while the clock may have been
        reset. The library does not hide that and does not retry it. The cached
        capabilities are dropped once the request has been sent, also if it
        failed, and are fetched again with the next call that needs them. An
        answer that does not say ``{"ok":true}`` raises ``InvalidResponseError``.
        ``AuthenticationError`` is raised for a 401, ``ForbiddenError`` for a
        403, and an answer of 503 is retried and then raises ``DeviceBusyError``.

        On awtrix-linux, the route answered 405 for GET, PUT, PATCH, DELETE and
        HEAD, 204 for OPTIONS, 401 without the login or with a wrong one, and 403
        with the code ``forbiddenOrigin`` for a foreign ``Origin``. It answered
        200 with ``{"ok":true}`` and carried the reset out for a JSON body, a
        text body, a broken JSON body, a query and a percent-encoded path, so
        none of these stops it. With a data folder that could not be written to,
        it answered 200 and restarted all the same, but the system configuration
        and the identity file in that folder were kept, so a 200 is no proof
        that everything was erased. The library sends no body and no query.

        Nothing here was seen on a hardware clock.
        """
        await self._client._send(factory_reset_device(confirm=confirm))
