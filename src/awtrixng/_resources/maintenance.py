"""The ``maintenance`` methods of the clients."""

import asyncio
import os
from collections.abc import Collection
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

from awtrixng._backup_collect import plan_create_backup
from awtrixng._backup_plan import run_plan, run_plan_async
from awtrixng._backup_restore import check_restore_arguments, plan_restore_backup
from awtrixng._firmware import (
    IMAGE_LIMIT,
    TOLERATED_POLLING,
    Confirmation,
    check_arguments,
    check_image_size,
    firmware_name,
    may_have_started,
)
from awtrixng._reading import read_file
from awtrixng._requests.device import get_state
from awtrixng._requests.firmware import (
    check_firmware_name,
    require_firmware_confirmation,
    update_firmware,
)
from awtrixng._requests.maintenance import (
    check_backup_name,
    factory_reset_device,
    require_restore_confirmation,
    restore_backup,
)
from awtrixng.backup import Backup
from awtrixng.exceptions import (
    ApiError,
    AwtrixError,
    ConnectionFailed,
    FirmwareUpdateError,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng.models.backup import BackupKind, BackupRestoreResult
from awtrixng.models.firmware import FirmwareUpdateResult
from awtrixng.models.restore import RestoreResult

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient

# A str is always a path, never the content of a file.
RestoreSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview
# A str is always a path, never the content of a file.
BackupSource: TypeAlias = (
    Backup | str | os.PathLike[str] | bytes | bytearray | memoryview
)
# A str is always a path, never the content of a file.
FirmwareSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview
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
        return read_file(resolved), name
    return resolved, name


async def _read_backup_async(
    backup: RestoreSource,
) -> tuple[bytes | bytearray | memoryview, str]:
    """Do what ``_read_backup`` does, reading the file in a thread."""
    resolved, name = _resolve_backup(backup)
    if isinstance(resolved, Path):
        return await asyncio.to_thread(read_file, resolved), name
    return resolved, name


def _backup_of(source: object) -> Backup | Path | bytes | bytearray | memoryview:
    """Return the backup, or what it is read from, without reading a file.

    ``ValueError`` is raised for another type; the message never holds the value.
    """
    if isinstance(source, Backup | bytes | bytearray | memoryview):
        return source
    if not isinstance(source, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "backup must be a Backup, a path or bytes, not " + type(source).__name__
        )
    try:
        return Path(source)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("backup must be a Backup, a path or bytes") from None


def _read_backup_of(source: object) -> Backup:
    """Return the backup of ``source``, reading a file or the bytes if needed."""
    resolved = _backup_of(source)
    if isinstance(resolved, Backup):
        return resolved
    if isinstance(resolved, Path):
        return Backup.load(resolved)
    return Backup.from_bytes(resolved)


async def _read_backup_of_async(source: object) -> Backup:
    """Do what ``_read_backup_of`` does, in a thread."""
    resolved = _backup_of(source)
    if isinstance(resolved, Backup):
        return resolved
    if isinstance(resolved, Path):
        return await asyncio.to_thread(Backup.load, resolved)
    return await asyncio.to_thread(Backup.from_bytes, resolved)


def _resolve_image(
    image: FirmwareSource, filename: str | None
) -> tuple[Path | bytes | bytearray | memoryview, str | None]:
    """Return what to send and the name to send it under, without reading a file.

    The name is ``None`` if neither the caller nor a file gives one. A name is
    checked here, so that a file is not read for a name that cannot be sent. The
    messages never hold the path, the name or the data.
    """
    if filename is not None:
        check_firmware_name(filename)
    if isinstance(image, bytes | bytearray | memoryview):
        return image, filename
    if not isinstance(image, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "image must be a path or bytes, not " + type(image).__name__
        )
    try:
        path = Path(image)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("image must be a path or bytes") from None
    return path, check_firmware_name(path.name) if filename is None else filename


def _read_image(
    source: Path | bytes | bytearray | memoryview,
) -> bytes | bytearray | memoryview:
    """Return the data, after reading a file completely."""
    if isinstance(source, Path):
        return read_file(source)
    return source


async def _read_image_async(
    source: Path | bytes | bytearray | memoryview,
) -> bytes | bytearray | memoryview:
    """Do what ``_read_image`` does, reading the file in a thread."""
    if isinstance(source, Path):
        return await asyncio.to_thread(read_file, source)
    return source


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
        the clock makes. The clock has no route that makes a backup, and
        ``Backup.to_firmware_zip`` makes a file in the same layout from a backup
        of this library, whose ``data`` this method takes. The file is sent as it
        is. A ``Backup`` of this library is another format: this method does not
        take it and the clock refuses it, and ``restore_backup`` does not take the
        file of the web UI.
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
        answers a method other than POST with 404 on an ESP32 and an ESP32-S3,
        and with 405 on a TC002.

        The tests and the probes used generated backups only. Nothing here was
        seen on a hardware clock.
        """
        require_restore_confirmation(confirm)
        data, name = _read_backup(backup)
        return self._client._send(restore_backup(data, name, confirm=confirm))

    def create_backup(
        self,
        *,
        include_secrets: bool = False,
        kinds: Collection[BackupKind] | None = None,
    ) -> Backup:
        """Read the settings and data of the clock into a ``Backup`` of this library.

        This only reads: nothing on the clock changes. The result is not the ZIP
        file that the web UI of a clock makes, which the clock has no route to
        make, but a format of this library (``Backup.to_bytes`` and ``save``),
        which ``restore_backup`` takes back. ``Backup.to_firmware_zip`` turns it
        into a file in the layout of the web UI, which ``restore`` sends to the
        clock, also to one in setup mode. ``kinds`` limits the backup to some
        of ``"settings"``, ``"system"``, ``"app_order"``, ``"radio_stations"``,
        ``"icons"``, ``"icon_origins"``, ``"melodies"``, ``"palettes"``,
        ``"mp3"`` and ``"scripts"``; ``None`` takes all. A kind that the clock
        cannot give is listed in ``Backup.skipped`` with a reason code, and
        anything left out inside a kind in ``Backup.warnings`` with a code and a
        count. Neither holds a name or a value.

        ``include_secrets`` asks for the secrets of the system configuration,
        which are left out by default. Nothing is asked for them without it.

        ``ValueError`` is raised, before anything is read, for an
        ``include_secrets`` that is no ``bool`` and for ``kinds`` that is a ``str``,
        is empty or holds a value that is no kind. A connection that fails, a
        request that times out, a wrong login (``AuthenticationError``) and any
        answer with an error that is not named for a kind are raised at once, and
        no partial backup is returned.
        """
        plan = plan_create_backup(include_secrets=include_secrets, kinds=kinds)
        return run_plan(self._client, plan)

    def restore_backup(
        self,
        backup: BackupSource,
        *,
        confirm: bool = False,
        kinds: Collection[BackupKind] | None = None,
        system: bool = False,
        dry_run: bool = False,
    ) -> BackupRestoreResult:
        """Put a ``Backup`` of this library on the clock, which merges it into what is there.

        ``backup`` is a ``Backup``, a path (``str`` or ``os.PathLike``) of a file
        that ``Backup.save`` wrote, or the bytes of ``Backup.to_bytes``. A ``str``
        is always a path, never the content. This is not ``restore``, which sends
        the ZIP file of the web UI of a clock and refuses a backup of this library.

        With ``dry_run=True`` nothing is sent to the clock, not even a read: the
        backup is checked and the result says what would be sent, by kind. A dry
        run needs no ``confirm``. Otherwise nothing is sent, and no file is read,
        unless ``confirm`` is ``True`` itself: ``1``, ``"yes"`` and ``None`` do not
        confirm, and ``ConfirmationRequiredError`` is raised.

        ``kinds`` limits the restore to some kinds, as for ``create_backup``. The
        system configuration is only sent with ``system=True``, as it can change
        the login and the Wi-Fi of the clock. ``ValueError`` is raised, before
        anything is sent, for a ``backup`` of another type, for ``kinds`` that is
        not valid and for a ``system`` or ``dry_run`` that is no ``bool``, and
        ``BackupFormatError`` for a backup that is no valid backup of this library
        or holds an entry that cannot be sent. A path of a folder raises
        ``IsADirectoryError``, without the path, as ``Backup.load`` does. The whole
        backup is checked before the first request.
        """
        wanted = check_restore_arguments(
            confirm=confirm, kinds=kinds, system=system, dry_run=dry_run
        )
        loaded = _read_backup_of(backup)
        plan = plan_restore_backup(
            loaded,
            wanted,
            explicit=kinds is not None,
            system=system,
            dry_run=dry_run,
        )
        return run_plan(self._client, plan)

    def update_firmware(
        self,
        image: FirmwareSource,
        *,
        filename: str | None = None,
        confirm: bool = False,
        timeout: float = 300.0,
        interval: float = 1.0,
    ) -> FirmwareUpdateResult:
        """Install a firmware on the clock, and wait until the new one runs.

        ``image`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The image comes from the firmware project, and the
        library checks none of its content. ``updateImage`` in
        ``device.state()`` names the file that the clock takes; by the upstream
        description that is ``firmware-awtrix-ng.bin`` on an ESP32,
        ``firmware-awtrix-ng-s3-octal.bin`` or ``firmware-awtrix-ng-s3-quad.bin``
        on an ESP32-S3, ``awtrix-ng-tc002.awup`` on a TC002, and none on
        awtrix-linux.

        Nothing is sent, no file is read and not even the state of the clock is
        asked for unless ``confirm`` is ``True`` itself: ``1``, ``"yes"`` and
        ``None`` do not confirm, and ``ConfirmationRequiredError`` is raised, with
        a message that names the action and ``confirm=True``. ``confirm`` can only
        be given by keyword. The library keeps no copy of the firmware that is
        replaced, and there is no way back. A firmware that does not run can
        leave the clock unreachable over the network.

        ``filename`` is the name that the image is sent under. It is the name of
        the file for a path, and ``updateImage`` for bytes (``firmware.bin`` if
        the clock names none). The name must be the ``updateImage`` that the
        clock reports in its state, and ``ValueError`` is raised before anything
        is sent for another one. A clock that reports none, such as
        awtrix-linux, takes any name, and the check is left out. ``ValueError``
        is raised as well for an ``image`` of another type and for a name that
        cannot be sent (empty, or with a control character, a quote or a
        backslash); the messages never hold the path, the name or the data. A
        file that is missing raises ``FileNotFoundError``, a directory
        ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. Their messages come from the operating system and can hold
        the path, which is what a ``str`` is taken for even if it was meant as the
        content of the image. The file is read completely into memory and the
        request body is built from it in memory, so a file read from a path or
        ``bytes`` is held twice, and ``bytearray`` or ``memoryview`` data three
        times, while it is sent.

        ``timeout`` and ``interval`` are in seconds, and ``TypeError`` or
        ``ValueError`` is raised for one that cannot be used, before anything is
        sent. The state of the clock is read once before the upload, and an
        error of that read is raised with nothing uploaded. On a ``tc002`` an
        image of more than 8 MiB (8388608 bytes) raises ``PayloadTooLargeError``
        before it is sent, by the upstream limit; the platform comes from the
        capabilities. If the clock answers them with an error, or with something
        that cannot be read, the image is sent and the clock decides. If the clock
        cannot be reached for them, that error is raised and nothing is sent. Only
        the number of bytes that are sent as the image is checked (the size of a
        ``memoryview`` counts in bytes, not in items), and no limit is checked for
        another platform.

        The upload is sent once, with the ``upload_timeout`` of the client, and is
        never repeated, also not for a busy clock. The errors of the clock are
        raised as they are: ``ConflictError`` (409, by the upstream description
        ``notNewer``, ``updateBusy`` or ``insufficientStorage`` on a TC002),
        ``PayloadTooLargeError`` (413), ``BadRequestError`` (400, by the upstream
        description ``wrongChip``, ``invalidPackage`` or ``wrongTarget``),
        ``AuthenticationError`` (401), ``ForbiddenError`` (403, by the upstream
        description also in the setup mode), ``DeviceBusyError`` (503)
        and ``ApiError`` for a 501 (``notSupported``). An error that comes after
        the clock began to write, such as a 5xx or a 400, can leave the clock
        changed. A connection that cannot be made raises ``ConnectionFailed`` or
        ``RequestTimeout`` with nothing sent. A connection that is lost after the
        upload started is no failure: an ESP32 drops it by the upstream
        description when it has taken the file, so the call goes on to confirm,
        and keeps that error as the cause of a later one. That holds for every
        loss of the connection except one that was never made (a refused or
        timed out connect, or no free connection of the pool): a write that
        failed at its very first bytes, as on a connection that the clock had
        closed, cannot be told from one that failed later, so it is taken for a
        started upload, and the call then waits for ``timeout`` and raises
        ``FirmwareUpdateError`` with the reason ``"not_confirmed"`` if the clock
        did not change. An answer to the upload that says 200 but cannot be read
        raises ``InvalidResponseError`` and no confirmation follows, although the
        clock may have accepted the file.

        By the upstream description, an ESP32 and an ESP32-S3 check the file
        first, answer 200 with ``{"ok":true}`` and then restart, and a TC002
        answers 200 with ``{"ok":true,"applying":true}``, installs the image and
        restarts, and its new version has to run for one minute before it is
        kept. After the answer the state of the clock is read every ``interval``
        seconds, the first time at once, and ``timeout`` counts from the end of
        the upload. An attempt takes at most 5 seconds, less if the ``timeout``
        of the client or the time left is shorter. A connection that fails, a
        request that times out, a busy or unavailable clock and an answer that
        cannot be read keep the confirmation going. Every other error, such as a
        wrong login or a 403 of a clock that restarted into its setup mode, is
        raised at once. The update is confirmed when the clock reports another
        version or a lower uptime than before the upload, and the result is a
        ``FirmwareUpdateResult``. A version that was installed again shows by the
        uptime only, so ``version`` equals ``previous_version`` then.
        ``FirmwareUpdateError`` is raised with the reason ``"failed"`` when the
        clock reports the update state ``failed`` (by the upstream description a
        TC002 does), and with
        ``"not_confirmed"`` when nothing was confirmed within ``timeout``. A
        ``failed`` that was reported before the upload counts only after the
        clock reported something else, was gone, or reports another release or
        error text; a ``failed`` that stays as it was, with the same release and
        error text, is not taken for the result of this upload, and the call
        ends with ``"not_confirmed"`` after ``timeout``. ``previous_version`` and
        ``version`` are shown in the ``repr`` of ``FirmwareUpdateError``. The
        error text of the clock is in ``update_error`` only, never in the
        message.

        A confirmation proves that the clock reports another version or has
        restarted, and no more. It does not prove that the new firmware goes on
        running: by the upstream description a TC002 keeps a new version only
        after one minute of running, and a return to the old one after that is
        not waited for. The login and the Wi-Fi settings can differ after an
        update, which the library does not look at. The cached capabilities are
        dropped once the upload has been sent and again when the call ends, whether
        it succeeded or not, and are fetched again with the next call that needs
        them. A call that is interrupted, such as by the cancellation of an
        asynchronous task, does not undo an upload that was sent: the clock may
        install it all the same.

        On awtrix-linux, the state held an empty ``updateImage`` and no ``update``
        object. A POST of a file to ``/update`` answered 501 with the code
        ``notSupported`` for every name of the field, every name and type of the
        file, an empty file, an empty body, a raw body and a JSON body, and so did
        GET, PUT, PATCH, DELETE and HEAD; OPTIONS answered 204. A multipart body
        without parts was answered with 400 and no body. The answer was 401 for
        a missing and a wrong login, 403 with the code ``forbiddenOrigin`` for a
        foreign ``Origin``, and 413 with the code ``payloadTooLarge`` for a request
        body of more than 8388608 bytes (a file of 8388608 bytes makes a body of
        8388793, and one of 8387584 bytes was answered with 501), after which the
        connection was closed. With the login on, a missing and a wrong login
        were answered with 401 also for a large body, and the right one with 501
        or, for a large body, 413. ``/update/`` and ``/UPDATE`` were not found,
        ``/%75pdate`` and a query were answered like ``/update``. The version and
        the brightness were the same after the attempts. The uptime read 102 and
        105 seconds before a ``device.reboot()`` call and 106 after it, so it did
        not drop, and a lower uptime cannot show a restart there. A call of
        ``update_firmware`` raised a plain ``ApiError`` with the status 501 and
        the code ``notSupported`` on both clients, and the cached capabilities
        were dropped; that it sends one read of the state and one upload is
        checked by a test. No upload was taken, so the confirmation was not seen
        on any clock.

        The tests used generated images only, and no firmware was installed.
        Nothing here was seen on a hardware clock.
        """
        require_firmware_confirmation(confirm)
        check_arguments(timeout=timeout, interval=interval)
        client = self._client
        source, name = _resolve_image(image, filename)
        before = client._send(get_state())
        name = firmware_name(name, before.update_image)
        data = _read_image(source)
        size = memoryview(data).nbytes
        if size > IMAGE_LIMIT:
            check_image_size(size, self._platform())
        operation = update_firmware(data, name, confirm=confirm)
        started: AwtrixError | None = None
        try:
            client._attempt(operation)
        except (ConnectionFailed, RequestTimeout) as error:
            if not may_have_started(error):
                raise
            started = error
        confirmation = Confirmation(
            before, timeout=timeout, interval=interval, now=client._monotonic()
        )
        if started is not None:
            confirmation.failed(started)
        try:
            return self._confirm(confirmation)
        finally:
            client._capability_cache.drop()

    def _platform(self) -> str | None:
        """Return the platform of the clock, or None if it cannot be read."""
        try:
            return self._client._capabilities().platform.id
        except (ApiError, InvalidResponseError):
            return None

    def _confirm(self, confirmation: Confirmation) -> FirmwareUpdateResult:
        """Ask for the state until the update is confirmed, failed or out of time."""
        client = self._client
        while True:
            attempt_timeout = confirmation.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise confirmation.expired()
            try:
                state = client._attempt(get_state(attempt_timeout))
            except TOLERATED_POLLING as error:
                confirmation.failed(error)
            else:
                verdict = confirmation.observe(state)
                if isinstance(verdict, FirmwareUpdateError):
                    raise verdict
                if verdict is not None:
                    return verdict
            pause = confirmation.pause(client._monotonic())
            if pause is None:
                raise confirmation.expired()
            client._sleep(pause)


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
        the clock makes. The clock has no route that makes a backup, and
        ``Backup.to_firmware_zip`` makes a file in the same layout from a backup
        of this library, whose ``data`` this method takes. The file is sent as it
        is. A ``Backup`` of this library is another format: this method does not
        take it and the clock refuses it, and ``restore_backup`` does not take the
        file of the web UI.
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
        answers a method other than POST with 404 on an ESP32 and an ESP32-S3,
        and with 405 on a TC002.

        The tests and the probes used generated backups only. Nothing here was
        seen on a hardware clock.
        """
        require_restore_confirmation(confirm)
        data, name = await _read_backup_async(backup)
        return await self._client._send(restore_backup(data, name, confirm=confirm))

    async def create_backup(
        self,
        *,
        include_secrets: bool = False,
        kinds: Collection[BackupKind] | None = None,
    ) -> Backup:
        """Read the settings and data of the clock into a ``Backup`` of this library.

        This only reads: nothing on the clock changes. The result is not the ZIP
        file that the web UI of a clock makes, which the clock has no route to
        make, but a format of this library (``Backup.to_bytes`` and ``save``),
        which ``restore_backup`` takes back. ``Backup.to_firmware_zip`` turns it
        into a file in the layout of the web UI, which ``restore`` sends to the
        clock, also to one in setup mode. ``kinds`` limits the backup to some
        of ``"settings"``, ``"system"``, ``"app_order"``, ``"radio_stations"``,
        ``"icons"``, ``"icon_origins"``, ``"melodies"``, ``"palettes"``,
        ``"mp3"`` and ``"scripts"``; ``None`` takes all. A kind that the clock
        cannot give is listed in ``Backup.skipped`` with a reason code, and
        anything left out inside a kind in ``Backup.warnings`` with a code and a
        count. Neither holds a name or a value.

        ``include_secrets`` asks for the secrets of the system configuration,
        which are left out by default. Nothing is asked for them without it.

        ``ValueError`` is raised, before anything is read, for an
        ``include_secrets`` that is no ``bool`` and for ``kinds`` that is a ``str``,
        is empty or holds a value that is no kind. A connection that fails, a
        request that times out, a wrong login (``AuthenticationError``) and any
        answer with an error that is not named for a kind are raised at once, and
        no partial backup is returned.
        """
        plan = plan_create_backup(include_secrets=include_secrets, kinds=kinds)
        return await run_plan_async(self._client, plan)

    async def restore_backup(
        self,
        backup: BackupSource,
        *,
        confirm: bool = False,
        kinds: Collection[BackupKind] | None = None,
        system: bool = False,
        dry_run: bool = False,
    ) -> BackupRestoreResult:
        """Put a ``Backup`` of this library on the clock, which merges it into what is there.

        ``backup`` is a ``Backup``, a path (``str`` or ``os.PathLike``) of a file
        that ``Backup.save`` wrote, or the bytes of ``Backup.to_bytes``. A ``str``
        is always a path, never the content. This is not ``restore``, which sends
        the ZIP file of the web UI of a clock and refuses a backup of this library.

        With ``dry_run=True`` nothing is sent to the clock, not even a read: the
        backup is checked and the result says what would be sent, by kind. A dry
        run needs no ``confirm``. Otherwise nothing is sent, and no file is read,
        unless ``confirm`` is ``True`` itself: ``1``, ``"yes"`` and ``None`` do not
        confirm, and ``ConfirmationRequiredError`` is raised.

        ``kinds`` limits the restore to some kinds, as for ``create_backup``. The
        system configuration is only sent with ``system=True``, as it can change
        the login and the Wi-Fi of the clock. ``ValueError`` is raised, before
        anything is sent, for a ``backup`` of another type, for ``kinds`` that is
        not valid and for a ``system`` or ``dry_run`` that is no ``bool``, and
        ``BackupFormatError`` for a backup that is no valid backup of this library
        or holds an entry that cannot be sent. A path of a folder raises
        ``IsADirectoryError``, without the path, as ``Backup.load`` does. The whole
        backup is checked before the first request.
        """
        wanted = check_restore_arguments(
            confirm=confirm, kinds=kinds, system=system, dry_run=dry_run
        )
        loaded = await _read_backup_of_async(backup)
        # Checking the whole backup takes time that must not block the event loop.
        plan = await asyncio.to_thread(
            plan_restore_backup,
            loaded,
            wanted,
            explicit=kinds is not None,
            system=system,
            dry_run=dry_run,
        )
        return await run_plan_async(self._client, plan)

    async def update_firmware(
        self,
        image: FirmwareSource,
        *,
        filename: str | None = None,
        confirm: bool = False,
        timeout: float = 300.0,
        interval: float = 1.0,
    ) -> FirmwareUpdateResult:
        """Install a firmware on the clock, and wait until the new one runs.

        ``image`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The image comes from the firmware project, and the
        library checks none of its content. ``updateImage`` in
        ``device.state()`` names the file that the clock takes; by the upstream
        description that is ``firmware-awtrix-ng.bin`` on an ESP32,
        ``firmware-awtrix-ng-s3-octal.bin`` or ``firmware-awtrix-ng-s3-quad.bin``
        on an ESP32-S3, ``awtrix-ng-tc002.awup`` on a TC002, and none on
        awtrix-linux.

        Nothing is sent, no file is read and not even the state of the clock is
        asked for unless ``confirm`` is ``True`` itself: ``1``, ``"yes"`` and
        ``None`` do not confirm, and ``ConfirmationRequiredError`` is raised, with
        a message that names the action and ``confirm=True``. ``confirm`` can only
        be given by keyword. The library keeps no copy of the firmware that is
        replaced, and there is no way back. A firmware that does not run can
        leave the clock unreachable over the network.

        ``filename`` is the name that the image is sent under. It is the name of
        the file for a path, and ``updateImage`` for bytes (``firmware.bin`` if
        the clock names none). The name must be the ``updateImage`` that the
        clock reports in its state, and ``ValueError`` is raised before anything
        is sent for another one. A clock that reports none, such as
        awtrix-linux, takes any name, and the check is left out. ``ValueError``
        is raised as well for an ``image`` of another type and for a name that
        cannot be sent (empty, or with a control character, a quote or a
        backslash); the messages never hold the path, the name or the data. A
        file that is missing raises ``FileNotFoundError``, a directory
        ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. Their messages come from the operating system and can hold
        the path, which is what a ``str`` is taken for even if it was meant as the
        content of the image. The file is read completely into memory and the
        request body is built from it in memory, so a file read from a path or
        ``bytes`` is held twice, and ``bytearray`` or ``memoryview`` data three
        times, while it is sent.

        ``timeout`` and ``interval`` are in seconds, and ``TypeError`` or
        ``ValueError`` is raised for one that cannot be used, before anything is
        sent. The state of the clock is read once before the upload, and an
        error of that read is raised with nothing uploaded. On a ``tc002`` an
        image of more than 8 MiB (8388608 bytes) raises ``PayloadTooLargeError``
        before it is sent, by the upstream limit; the platform comes from the
        capabilities. If the clock answers them with an error, or with something
        that cannot be read, the image is sent and the clock decides. If the clock
        cannot be reached for them, that error is raised and nothing is sent. Only
        the number of bytes that are sent as the image is checked (the size of a
        ``memoryview`` counts in bytes, not in items), and no limit is checked for
        another platform.

        The upload is sent once, with the ``upload_timeout`` of the client, and is
        never repeated, also not for a busy clock. The errors of the clock are
        raised as they are: ``ConflictError`` (409, by the upstream description
        ``notNewer``, ``updateBusy`` or ``insufficientStorage`` on a TC002),
        ``PayloadTooLargeError`` (413), ``BadRequestError`` (400, by the upstream
        description ``wrongChip``, ``invalidPackage`` or ``wrongTarget``),
        ``AuthenticationError`` (401), ``ForbiddenError`` (403, by the upstream
        description also in the setup mode), ``DeviceBusyError`` (503)
        and ``ApiError`` for a 501 (``notSupported``). An error that comes after
        the clock began to write, such as a 5xx or a 400, can leave the clock
        changed. A connection that cannot be made raises ``ConnectionFailed`` or
        ``RequestTimeout`` with nothing sent. A connection that is lost after the
        upload started is no failure: an ESP32 drops it by the upstream
        description when it has taken the file, so the call goes on to confirm,
        and keeps that error as the cause of a later one. That holds for every
        loss of the connection except one that was never made (a refused or
        timed out connect, or no free connection of the pool): a write that
        failed at its very first bytes, as on a connection that the clock had
        closed, cannot be told from one that failed later, so it is taken for a
        started upload, and the call then waits for ``timeout`` and raises
        ``FirmwareUpdateError`` with the reason ``"not_confirmed"`` if the clock
        did not change. An answer to the upload that says 200 but cannot be read
        raises ``InvalidResponseError`` and no confirmation follows, although the
        clock may have accepted the file.

        By the upstream description, an ESP32 and an ESP32-S3 check the file
        first, answer 200 with ``{"ok":true}`` and then restart, and a TC002
        answers 200 with ``{"ok":true,"applying":true}``, installs the image and
        restarts, and its new version has to run for one minute before it is
        kept. After the answer the state of the clock is read every ``interval``
        seconds, the first time at once, and ``timeout`` counts from the end of
        the upload. An attempt takes at most 5 seconds, less if the ``timeout``
        of the client or the time left is shorter. A connection that fails, a
        request that times out, a busy or unavailable clock and an answer that
        cannot be read keep the confirmation going. Every other error, such as a
        wrong login or a 403 of a clock that restarted into its setup mode, is
        raised at once. The update is confirmed when the clock reports another
        version or a lower uptime than before the upload, and the result is a
        ``FirmwareUpdateResult``. A version that was installed again shows by the
        uptime only, so ``version`` equals ``previous_version`` then.
        ``FirmwareUpdateError`` is raised with the reason ``"failed"`` when the
        clock reports the update state ``failed`` (by the upstream description a
        TC002 does), and with
        ``"not_confirmed"`` when nothing was confirmed within ``timeout``. A
        ``failed`` that was reported before the upload counts only after the
        clock reported something else, was gone, or reports another release or
        error text; a ``failed`` that stays as it was, with the same release and
        error text, is not taken for the result of this upload, and the call
        ends with ``"not_confirmed"`` after ``timeout``. ``previous_version`` and
        ``version`` are shown in the ``repr`` of ``FirmwareUpdateError``. The
        error text of the clock is in ``update_error`` only, never in the
        message.

        A confirmation proves that the clock reports another version or has
        restarted, and no more. It does not prove that the new firmware goes on
        running: by the upstream description a TC002 keeps a new version only
        after one minute of running, and a return to the old one after that is
        not waited for. The login and the Wi-Fi settings can differ after an
        update, which the library does not look at. The cached capabilities are
        dropped once the upload has been sent and again when the call ends, whether
        it succeeded or not, and are fetched again with the next call that needs
        them. A call that is interrupted, such as by the cancellation of an
        asynchronous task, does not undo an upload that was sent: the clock may
        install it all the same.

        On awtrix-linux, the state held an empty ``updateImage`` and no ``update``
        object. A POST of a file to ``/update`` answered 501 with the code
        ``notSupported`` for every name of the field, every name and type of the
        file, an empty file, an empty body, a raw body and a JSON body, and so did
        GET, PUT, PATCH, DELETE and HEAD; OPTIONS answered 204. A multipart body
        without parts was answered with 400 and no body. The answer was 401 for
        a missing and a wrong login, 403 with the code ``forbiddenOrigin`` for a
        foreign ``Origin``, and 413 with the code ``payloadTooLarge`` for a request
        body of more than 8388608 bytes (a file of 8388608 bytes makes a body of
        8388793, and one of 8387584 bytes was answered with 501), after which the
        connection was closed. With the login on, a missing and a wrong login
        were answered with 401 also for a large body, and the right one with 501
        or, for a large body, 413. ``/update/`` and ``/UPDATE`` were not found,
        ``/%75pdate`` and a query were answered like ``/update``. The version and
        the brightness were the same after the attempts. The uptime read 102 and
        105 seconds before a ``device.reboot()`` call and 106 after it, so it did
        not drop, and a lower uptime cannot show a restart there. A call of
        ``update_firmware`` raised a plain ``ApiError`` with the status 501 and
        the code ``notSupported`` on both clients, and the cached capabilities
        were dropped; that it sends one read of the state and one upload is
        checked by a test. No upload was taken, so the confirmation was not seen
        on any clock.

        The tests used generated images only, and no firmware was installed.
        Nothing here was seen on a hardware clock.
        """
        require_firmware_confirmation(confirm)
        check_arguments(timeout=timeout, interval=interval)
        client = self._client
        source, name = _resolve_image(image, filename)
        before = await client._send(get_state())
        name = firmware_name(name, before.update_image)
        data = await _read_image_async(source)
        size = memoryview(data).nbytes
        if size > IMAGE_LIMIT:
            check_image_size(size, await self._platform())
        operation = update_firmware(data, name, confirm=confirm)
        started: AwtrixError | None = None
        try:
            await client._attempt(operation)
        except (ConnectionFailed, RequestTimeout) as error:
            if not may_have_started(error):
                raise
            started = error
        confirmation = Confirmation(
            before, timeout=timeout, interval=interval, now=client._monotonic()
        )
        if started is not None:
            confirmation.failed(started)
        try:
            return await self._confirm(confirmation)
        finally:
            client._capability_cache.drop()

    async def _platform(self) -> str | None:
        """Return the platform of the clock, or None if it cannot be read."""
        try:
            return (await self._client._capabilities()).platform.id
        except (ApiError, InvalidResponseError):
            return None

    async def _confirm(self, confirmation: Confirmation) -> FirmwareUpdateResult:
        """Ask for the state until the update is confirmed, failed or out of time."""
        client = self._client
        while True:
            attempt_timeout = confirmation.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise confirmation.expired()
            try:
                state = await client._attempt(get_state(attempt_timeout))
            except TOLERATED_POLLING as error:
                confirmation.failed(error)
            else:
                verdict = confirmation.observe(state)
                if isinstance(verdict, FirmwareUpdateError):
                    raise verdict
                if verdict is not None:
                    return verdict
            pause = confirmation.pause(client._monotonic())
            if pause is None:
                raise confirmation.expired()
            await client._sleep(pause)
