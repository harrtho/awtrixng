"""The ``maintenance`` methods of the clients."""

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

from awtrixng._requests.maintenance import (
    check_backup_name,
    factory_reset_device,
    require_restore_confirmation,
    restore_backup,
)
from awtrixng.models.restore import RestoreResult

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient

# A str is always a path, never the content of a file.
RestoreSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview
# What the name of a backup is when it is bytes.
_BACKUP_NAME = "backup.zip"


def _resolve_backup(
    backup: RestoreSource,
) -> tuple[Path | bytes | bytearray | memoryview, str]:
    """Return what to send and the name to send it under, without reading a file.

    The name is checked here, so that a file is not read for a name that cannot
    be sent. The messages never hold the path, the name or the data.
    """
    if isinstance(backup, bytes | bytearray | memoryview):
        return backup, _BACKUP_NAME
    if not isinstance(backup, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "backup must be a path or bytes, not " + type(backup).__name__
        )
    try:
        path = Path(backup)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("backup must be a path or bytes") from None
    return path, check_backup_name(path.name)


def _read_backup(backup: RestoreSource) -> tuple[bytes | bytearray | memoryview, str]:
    """Return the data and the name, after reading a file completely."""
    resolved, name = _resolve_backup(backup)
    if isinstance(resolved, Path):
        return resolved.read_bytes(), name
    return resolved, name


async def _read_backup_async(
    backup: RestoreSource,
) -> tuple[bytes | bytearray | memoryview, str]:
    """Do what ``_read_backup`` does, reading the file in a thread."""
    resolved, name = _resolve_backup(backup)
    if isinstance(resolved, Path):
        return await asyncio.to_thread(resolved.read_bytes), name
    return resolved, name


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

    def restore(self, backup: RestoreSource, *, confirm: bool = False) -> RestoreResult:
        """Restore a backup of the clock, which overwrites what the backup holds.

        By the upstream description, a backup is the ZIP file that the web UI of
        the clock makes. The library makes none, and sends the file as it is.
        ``backup`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. A path is sent under the name of its file, and bytes
        under ``backup.zip``. The content is not checked here, and the clock
        decides what it accepts.

        Nothing is sent, and no file is read, unless ``confirm`` is ``True``
        itself: ``1``, ``"yes"`` and ``None`` do not confirm, and
        ``ConfirmationRequiredError`` is raised, with a message that names the
        action and ``confirm=True``. ``confirm`` can only be given by keyword. The
        library keeps no copy of what is replaced, and there is no way back.

        ``ValueError`` is raised, before anything is sent, for a ``backup`` of
        another type and for a file name that cannot be sent (empty, or with a
        control character, a quote or a backslash); the messages never hold the
        path, the name or the data. A file that is missing raises
        ``FileNotFoundError``, a directory ``IsADirectoryError``, and other
        problems of reading the file ``OSError``. The file is read completely into
        memory and the request body is built from it in memory, so a file read
        from a path or ``bytes`` is held twice, and ``bytearray`` or
        ``memoryview`` data three times, while it is sent.

        The result is a ``RestoreResult``: ``applied`` counts what the clock
        applied, by kind, and ``warnings`` are its notes about entries that it
        skipped. Skipped entries are no error, so ``applied.skipped`` and the
        warnings are worth a look. By the upstream description, the entries are
        the Wi-Fi details, the system configuration, the settings, the order of
        the apps, the radio stations, the icons with their links to the hub, the
        melodies, the palettes, MP3 files and scripts. A file of the configuration
        over 64 KiB, and the links of icons over 16 KiB, were skipped with a
        warning on ``awtrix-linux``. The warnings, the error and the unknown keys
        of the result are private, as they can name the entries of the file, and
        are left out of ``repr``, of ``str`` and of the log.

        A backup that the clock rejects raises ``RestoreRejectedError``, a
        ``BadRequestError``, with the result in ``result``. It does not mean that
        nothing changed: entries that were applied before the rejection stay
        applied, and the clock does not roll back (seen on ``awtrix-linux``, for a
        backup that was cut off and one with a compressed entry after others). On
        ``awtrix-linux``, the reasons were a file that is no ZIP, one without
        ``manifest.json`` first, one of another app or of a format above 1, a
        manifest over 4 KiB, a compressed entry, and an archive that was cut off
        (``truncated archive``); one that was cut off inside its central directory
        was accepted with a 200 all the same. The text of the reason never held
        anything of the file. A 400 with another body, such as ``no file
        received`` for a request without a file part, stays a ``BadRequestError``.
        A 413 (``PayloadTooLargeError``) answered a file of 9 MiB and above, while
        a file of just under 8 MiB was taken. ``AuthenticationError`` is raised
        for a 401, which came before anything was changed, ``ForbiddenError`` for
        a 403, and an answer of 503 is retried and then raises
        ``DeviceBusyError``. A 507 that says "restored, not saved yet" raises
        ``NotPersistedError``: the backup has been applied in memory and is lost
        with a restart (seen on ``awtrix-linux`` with a data folder that could not
        be written to: the settings and the system configuration were active all
        the same, and an icon too where its own folder could be written to, and
        not where nothing could). Any other 507 raises
        ``InsufficientStorageError``.

        By the upstream description, the Wi-Fi details and the system
        configuration take effect after a restart of the clock, while the settings
        and the radio stations take effect at once; the library does not restart
        the clock, so call ``device.reboot`` if they should. On ``awtrix-linux``
        the system configuration was read back at once and stayed after a restart.
        A restored system configuration can change the login of the clock: on
        ``awtrix-linux`` the new login was needed from the next request on, and
        the old one was answered with 401. The library does not change the login
        of the client, so create a new client with the new one. A restored Wi-Fi
        file counted as applied on ``awtrix-linux``, which shows no network name
        before or after a restart, so nothing is claimed about it taking effect
        there. The cached capabilities are dropped once the request has been sent,
        whether it succeeded or not, and are fetched again with the next call that
        needs them.

        The longer ``upload_timeout`` of the client applies. A request that times
        out is never retried, and the clock may have restored the backup all the
        same: ``RequestTimeout`` can be raised for a restore that succeeded or
        went on. The same holds for a connection that is lost during the call. The
        upstream documentation says that a login is checked after the whole upload
        was sent, which was not looked at. On ``awtrix-linux``, the route answered
        405 for GET, PUT, PATCH, DELETE and HEAD, and 403 with the code
        ``forbiddenOrigin`` for a foreign ``Origin``, which changed nothing; the
        library sends no ``Origin``. By the upstream description, the route
        answers 404 on an ESP32 and an ESP32-S3.

        The tests and the probes used generated backups only. Nothing here was
        seen on a hardware clock.
        """
        require_restore_confirmation(confirm)
        data, name = _read_backup(backup)
        return self._client._send(restore_backup(data, name, confirm=confirm))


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

    async def restore(
        self, backup: RestoreSource, *, confirm: bool = False
    ) -> RestoreResult:
        """Restore a backup of the clock, which overwrites what the backup holds.

        By the upstream description, a backup is the ZIP file that the web UI of
        the clock makes. The library makes none, and sends the file as it is.
        ``backup`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. A path is sent under the name of its file, and bytes
        under ``backup.zip``. The content is not checked here, and the clock
        decides what it accepts.

        Nothing is sent, and no file is read, unless ``confirm`` is ``True``
        itself: ``1``, ``"yes"`` and ``None`` do not confirm, and
        ``ConfirmationRequiredError`` is raised, with a message that names the
        action and ``confirm=True``. ``confirm`` can only be given by keyword. The
        library keeps no copy of what is replaced, and there is no way back.

        ``ValueError`` is raised, before anything is sent, for a ``backup`` of
        another type and for a file name that cannot be sent (empty, or with a
        control character, a quote or a backslash); the messages never hold the
        path, the name or the data. A file that is missing raises
        ``FileNotFoundError``, a directory ``IsADirectoryError``, and other
        problems of reading the file ``OSError``. The file is read completely into
        memory and the request body is built from it in memory, so a file read
        from a path or ``bytes`` is held twice, and ``bytearray`` or
        ``memoryview`` data three times, while it is sent.

        The result is a ``RestoreResult``: ``applied`` counts what the clock
        applied, by kind, and ``warnings`` are its notes about entries that it
        skipped. Skipped entries are no error, so ``applied.skipped`` and the
        warnings are worth a look. By the upstream description, the entries are
        the Wi-Fi details, the system configuration, the settings, the order of
        the apps, the radio stations, the icons with their links to the hub, the
        melodies, the palettes, MP3 files and scripts. A file of the configuration
        over 64 KiB, and the links of icons over 16 KiB, were skipped with a
        warning on ``awtrix-linux``. The warnings, the error and the unknown keys
        of the result are private, as they can name the entries of the file, and
        are left out of ``repr``, of ``str`` and of the log.

        A backup that the clock rejects raises ``RestoreRejectedError``, a
        ``BadRequestError``, with the result in ``result``. It does not mean that
        nothing changed: entries that were applied before the rejection stay
        applied, and the clock does not roll back (seen on ``awtrix-linux``, for a
        backup that was cut off and one with a compressed entry after others). On
        ``awtrix-linux``, the reasons were a file that is no ZIP, one without
        ``manifest.json`` first, one of another app or of a format above 1, a
        manifest over 4 KiB, a compressed entry, and an archive that was cut off
        (``truncated archive``); one that was cut off inside its central directory
        was accepted with a 200 all the same. The text of the reason never held
        anything of the file. A 400 with another body, such as ``no file
        received`` for a request without a file part, stays a ``BadRequestError``.
        A 413 (``PayloadTooLargeError``) answered a file of 9 MiB and above, while
        a file of just under 8 MiB was taken. ``AuthenticationError`` is raised
        for a 401, which came before anything was changed, ``ForbiddenError`` for
        a 403, and an answer of 503 is retried and then raises
        ``DeviceBusyError``. A 507 that says "restored, not saved yet" raises
        ``NotPersistedError``: the backup has been applied in memory and is lost
        with a restart (seen on ``awtrix-linux`` with a data folder that could not
        be written to: the settings and the system configuration were active all
        the same, and an icon too where its own folder could be written to, and
        not where nothing could). Any other 507 raises
        ``InsufficientStorageError``.

        By the upstream description, the Wi-Fi details and the system
        configuration take effect after a restart of the clock, while the settings
        and the radio stations take effect at once; the library does not restart
        the clock, so call ``device.reboot`` if they should. On ``awtrix-linux``
        the system configuration was read back at once and stayed after a restart.
        A restored system configuration can change the login of the clock: on
        ``awtrix-linux`` the new login was needed from the next request on, and
        the old one was answered with 401. The library does not change the login
        of the client, so create a new client with the new one. A restored Wi-Fi
        file counted as applied on ``awtrix-linux``, which shows no network name
        before or after a restart, so nothing is claimed about it taking effect
        there. The cached capabilities are dropped once the request has been sent,
        whether it succeeded or not, and are fetched again with the next call that
        needs them.

        The longer ``upload_timeout`` of the client applies. A request that times
        out is never retried, and the clock may have restored the backup all the
        same: ``RequestTimeout`` can be raised for a restore that succeeded or
        went on. The same holds for a connection that is lost during the call. The
        upstream documentation says that a login is checked after the whole upload
        was sent, which was not looked at. On ``awtrix-linux``, the route answered
        405 for GET, PUT, PATCH, DELETE and HEAD, and 403 with the code
        ``forbiddenOrigin`` for a foreign ``Origin``, which changed nothing; the
        library sends no ``Origin``. By the upstream description, the route
        answers 404 on an ESP32 and an ESP32-S3.

        The tests and the probes used generated backups only. Nothing here was
        seen on a hardware clock.
        """
        require_restore_confirmation(confirm)
        data, name = await _read_backup_async(backup)
        return await self._client._send(restore_backup(data, name, confirm=confirm))
