"""A backup of a clock that this library makes and reads itself."""

import contextlib
import errno
import os
import stat
import tempfile
from collections.abc import Collection, Iterable, Mapping
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any, BinaryIO, NoReturn, TypeVar

from pydantic import SecretStr

from awtrixng._backup_format import (
    MAX_ARCHIVE_BYTES,
    MAX_SKIPPED,
    MAX_WARNINGS,
    BackupMeta,
    check_entries,
    describe_archive,
    read_archive,
    write_archive,
)
from awtrixng._backup_plan import check_kinds
from awtrixng.exceptions import BackupError
from awtrixng.models.backup import (
    BackupDescription,
    BackupKind,
    BackupSkipped,
    BackupWarning,
)

_TEXT_MAX = 64
_Note = TypeVar("_Note", BackupSkipped, BackupWarning)


def _check_text(value: object, what: str) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= _TEXT_MAX
        or any(not " " <= char <= "~" for char in value)
    ):
        raise ValueError(f"{what} must be 1 to 64 printable ASCII characters")
    return value


def _check_notes(
    notes: Iterable[_Note], kind: type[_Note], what: str, limit: int
) -> tuple[_Note, ...]:
    """Return ``notes`` as a tuple, or raise ``ValueError`` naming ``what``.

    The notes are read once, so a generator works, and never more than one past
    ``limit``. Each must be exactly of ``kind``, as the manifest writes no other.
    """
    try:
        items = iter(notes)
    except TypeError:
        raise ValueError(f"{what} must hold {kind.__name__} notes") from None
    result = tuple(islice(items, limit + 1))
    if any(type(note) is not kind for note in result):
        raise ValueError(f"{what} must hold {kind.__name__} notes")
    if len(result) > limit:
        raise ValueError(f"{what} must hold at most {limit} notes")
    return result


def _as_path(path: object) -> Path:
    """Return ``path`` as a ``Path``, or raise ``ValueError`` without showing it."""
    if not isinstance(path, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            f"path must be a str or a path, not {type(path).__name__}"
        )
    try:
        result = Path(path)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("path must be a str or a path") from None
    if not result.name:
        raise ValueError("path must name a file")
    return result


def _nameless(error: OSError) -> OSError:
    """Return an error of the same class without the name of a file.

    The text of an ``OSError`` holds the path, which a message of this library
    never does. The number of the error and its description stay.
    """
    if error.errno is None:
        return OSError("the file cannot be used")
    return type(error)(error.errno, os.strerror(error.errno))


def _is_link(path: Path) -> bool:
    try:
        return stat.S_ISLNK(path.lstat().st_mode)
    except OSError:
        return False


def _is_folder(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _put_without_replacing(temporary: str, target: Path) -> None:
    """Link ``temporary`` to ``target``, and raise ``FileExistsError`` if it exists."""
    try:
        # Fails if there is a file or a link, and never replaces one.
        os.link(temporary, target)
    except FileExistsError:
        raise
    except OSError:
        # A file system without hard links: the check is not atomic.
        if os.path.lexists(target):
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST)) from None
        os.replace(temporary, target)


def _write_atomically(target: Path, data: bytes, *, overwrite: bool) -> None:
    """Write ``data`` to a new file of the rights ``0600`` and put it at ``target``.

    The file is written beside the target, flushed to the disk and then moved
    into place, so that a failure leaves nothing of it behind and an older file
    stays whole. Without ``overwrite`` an existing file is never replaced.
    """
    handle, temporary = tempfile.mkstemp(
        prefix=".awtrixng-backup-", suffix=".tmp", dir=target.parent
    )
    try:
        try:
            stream = os.fdopen(handle, "wb")
        except OSError:
            # fdopen does not close a descriptor it refuses, and an open file
            # cannot be removed on Windows. Only OSError: it is raised before
            # FileIO owns the descriptor, and once FileIO owns it, io.open
            # closes it itself.
            with contextlib.suppress(OSError):
                os.close(handle)
            raise
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, target)
        else:
            _put_without_replacing(temporary, target)
    finally:
        # Gone after a move, and removed after a link or a failure.
        with contextlib.suppress(OSError):
            os.unlink(temporary)
    _sync_folder(target.parent)


def _save(data: bytes, path: object, overwrite: object) -> None:
    """Write ``data`` to the file ``path`` of its owner only, without showing the path.

    A target that is a link raises ``BackupError``, and problems of the file
    system raise the usual ``OSError`` subclass without the path.
    """
    target = _as_path(path)
    if not isinstance(overwrite, bool):
        raise ValueError("overwrite must be a bool")  # noqa: TRY004
    failure: OSError | None = None
    try:
        if _is_link(target):
            raise BackupError("the target of a backup file is a link")
        _write_atomically(target, data, overwrite=overwrite)
    except OSError as error:
        failure = _nameless(error)
    if failure is not None:
        raise failure


def _check_wifi_password(value: object) -> SecretStr | None:
    """Return the password of the Wi-Fi as a ``SecretStr``, or raise ``ValueError``.

    The message names the argument and never the value.
    """
    if value is None:
        return None
    text = value.get_secret_value() if isinstance(value, SecretStr) else value
    if not isinstance(text, str):
        raise ValueError(  # noqa: TRY004
            f"wifi_password must be a str or a SecretStr, not {type(value).__name__}"
        )
    if not text:
        raise ValueError("wifi_password must not be empty")
    return SecretStr(text)


def _sync_folder(folder: Path) -> None:
    """Flush the folder entry to the disk where the system allows it."""
    with contextlib.suppress(OSError):
        descriptor = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _open_to_read(path: Path) -> BinaryIO:
    """Open ``path`` to read bytes, and close the descriptor if that fails."""
    # Not blocking, so that a pipe is not waited for before it is refused.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        return os.fdopen(descriptor, "rb")
    except OSError:
        # fdopen does not close a descriptor it refuses, such as one of a
        # folder on Linux. Only OSError: it is raised before FileIO owns the
        # descriptor, and once FileIO owns it, io.open closes it itself.
        with contextlib.suppress(OSError):
            os.close(descriptor)
        raise


class Backup:
    """A backup of one clock, which ``maintenance.create_backup`` returns.

    A backup holds the settings, files and scripts of a clock as a set of named
    entries, and says when it was made, by which version of the library, and for
    which platform and firmware. ``to_bytes`` writes it as a ZIP archive whose
    first entry is ``manifest.json`` with the format ``awtrixng-backup``, and
    ``from_bytes`` reads such an archive. It is a format of this library: the
    ZIP file that the web UI of a clock makes is another one, which
    ``from_bytes`` refuses, and which ``maintenance.restore`` takes, while a
    backup of this library is refused by ``maintenance.restore``.
    ``to_firmware_zip`` writes the backup in the layout of the file of the web
    UI, for ``maintenance.restore``.

    **A backup can hold secrets.** The data of scripts can hold tokens, and the
    system configuration holds the passwords of the clock if the backup was made
    with ``include_secrets=True``, in plain text and without encryption. Treat
    the data of a backup like a password file. ``repr``, ``str`` and the errors
    of this library show the numbers of entries and never a name or content, and
    a backup cannot be pickled or copied by ``copy``, as that would write the
    content somewhere without notice.

    The constructor checks the names and the sizes of the entries by the rules of
    the format, that ``skipped`` holds only notes of exactly the class
    ``BackupSkipped``, no more than there are kinds, and that ``warnings`` holds
    only notes of exactly the class ``BackupWarning``, at most 64. It raises
    ``ValueError`` for what a backup never holds, with a message that names the
    rule and never a name or content. It is meant for ``create_backup`` and
    ``from_bytes``, and a backup that is made by hand has to follow the names of
    the entries of the format.
    """

    __slots__ = ("_files", "_meta")

    def __init__(
        self,
        files: Mapping[str, bytes],
        *,
        created_at: datetime,
        library_version: str,
        platform: str,
        firmware_version: str,
        contains_secrets: bool = False,
        skipped: Iterable[BackupSkipped] = (),
        warnings: Iterable[BackupWarning] = (),
    ) -> None:
        if not isinstance(created_at, datetime) or created_at.tzinfo is None:
            raise ValueError("created_at must be a datetime with a time zone")
        if not isinstance(contains_secrets, bool):
            raise ValueError("contains_secrets must be a bool")  # noqa: TRY004
        self._files = check_entries(files)
        self._meta = BackupMeta(
            created_at=created_at.astimezone(UTC).replace(microsecond=0),
            library_version=_check_text(library_version, "library_version"),
            platform=_check_text(platform, "platform"),
            firmware_version=_check_text(firmware_version, "firmware_version"),
            contains_secrets=contains_secrets,
            skipped=_check_notes(skipped, BackupSkipped, "skipped", MAX_SKIPPED),
            warnings=_check_notes(warnings, BackupWarning, "warnings", MAX_WARNINGS),
        )

    @classmethod
    def _from_parts(cls, meta: BackupMeta, files: dict[str, bytes]) -> "Backup":
        backup = cls.__new__(cls)
        backup._files = files
        backup._meta = meta
        return backup

    @property
    def created_at(self) -> datetime:
        """When the backup was made, in UTC and to the second."""
        return self._meta.created_at

    @property
    def library_version(self) -> str:
        """The version of this library that made the backup."""
        return self._meta.library_version

    @property
    def platform(self) -> str:
        """The platform of the clock, such as ``"linux"`` or ``"tc002"``."""
        return self._meta.platform

    @property
    def firmware_version(self) -> str:
        """The version of the firmware of the clock when the backup was made."""
        return self._meta.firmware_version

    @property
    def contains_secrets(self) -> bool:
        """Whether the four secrets of the system configuration are in the backup.

        These are the Wi-Fi password, the MQTT password, the login password and the
        key of the script host, which ``include_secrets=True`` asks for and writes
        in plain text. This says nothing about the rest: the source and the data of a
        script and the addresses of radio stations can hold credentials too, so the
        whole backup is to be treated as sensitive, whatever this says.
        """
        return self._meta.contains_secrets

    @property
    def skipped(self) -> tuple[BackupSkipped, ...]:
        """The kinds of data that the backup lacks, each with a reason code."""
        return self._meta.skipped

    @property
    def warnings(self) -> tuple[BackupWarning, ...]:
        """What was left out inside a kind, as codes with counts."""
        return self._meta.warnings

    def describe(self) -> BackupDescription:
        """Return what the backup holds, without any of its content.

        The result has the format version, the time, the versions, the platform,
        whether the backup holds secrets, the number of items of each kind, the
        size of all entries together, and the kinds and entries that were left
        out. It holds no name of a file or a script and no value, so it can be
        shown or logged. Nothing is sent to a clock.
        """
        return describe_archive(self._meta, self._files)

    def to_bytes(self) -> bytes:
        """Return the backup as a ZIP archive.

        The first entry is ``manifest.json``, which names the format
        ``awtrixng-backup``, its version, the time, the versions, the platform,
        whether it holds secrets, the kinds that were left out, and the size and
        SHA-256 of every other entry. The same backup gives the same bytes. The
        bytes hold secrets if the backup does.
        """
        return write_archive(self._meta, self._files)

    @classmethod
    def from_bytes(cls, data: bytes | bytearray | memoryview) -> "Backup":
        """Read the ZIP archive of a backup that ``to_bytes`` wrote.

        ``BackupFormatError`` is raised, with a code in ``reason`` and no
        content in the message, for data that is no readable ZIP archive, for an
        archive that is too large or has more entries than a backup takes, for an
        entry that a backup never has (a name outside of the format, a folder, a
        link, a duplicate, an encrypted entry or an unknown compression), for a
        manifest that is not the first entry, is not valid or names another
        format or version, and for an entry whose size or SHA-256 differs from the
        manifest. Nothing larger than the limits of a backup (16 MiB for an entry,
        64 MiB in all and 4096 entries) is read into memory, whatever the archive
        declares. The ZIP file of the web UI of a clock is refused with the
        reason ``"wrong_format"``. ``ValueError`` is raised for data that is no
        ``bytes``, ``bytearray`` or ``memoryview``.
        """
        if not isinstance(data, bytes | bytearray | memoryview):
            raise ValueError(  # noqa: TRY004
                f"data must be bytes, not {type(data).__name__}"
            )
        meta, files = read_archive(data)
        return cls._from_parts(meta, files)

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> None:
        """Write the backup to a file, which only its owner can read.

        The file is created with the rights ``0600``, written beside its final
        place, flushed to the disk and then moved into place, so that a failure
        leaves neither a part of the file nor a temporary file, and an older file
        stays whole. An existing file raises ``FileExistsError`` unless
        ``overwrite`` is ``True``, and then it is replaced. A link is never
        followed or replaced: a target that is a link raises ``BackupError``. The
        folder must exist. **The file holds secrets** if the backup does, in
        plain text: it is not encrypted.

        ``ValueError`` is raised for a ``path`` that is neither a ``str`` nor a
        path, and for an ``overwrite`` that is not a ``bool``. Problems of the
        file system raise the usual ``OSError`` subclass, with the number and the
        description of the error and without the path, which a message of this
        library never holds. The rights are those of the file that
        ``tempfile.mkstemp`` creates, so a system without Unix rights keeps its
        own.
        """
        _save(self.to_bytes(), path, overwrite)

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> "Backup":
        """Read a backup from a file that ``save`` or ``to_bytes`` wrote.

        At most the size of the largest archive that a backup takes is read, and
        ``BackupFormatError`` with the reason ``"too_large"`` is raised for a
        larger file without reading the rest. A file that is no regular file, such
        as a pipe or a device, raises ``BackupError``, and is not read. A folder
        raises ``IsADirectoryError`` on every system, without the path. Anything
        else that ``from_bytes`` refuses raises ``BackupFormatError``. A link is
        followed. ``ValueError`` is raised for a ``path`` that is neither a
        ``str`` nor a path. Problems of the file system raise the usual
        ``OSError`` subclass, without the path in the message.
        """
        source = _as_path(path)
        failure: OSError | None = None
        data = b""
        not_regular = False
        try:
            with _open_to_read(source) as stream:
                not_regular = not stat.S_ISREG(os.fstat(stream.fileno()).st_mode)
                if not not_regular:
                    data = stream.read(MAX_ARCHIVE_BYTES + 1)
        except OSError as error:
            if isinstance(error, PermissionError) and _is_folder(source):
                # Windows refuses to open a folder with a PermissionError, where
                # other systems raise IsADirectoryError.
                failure = IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR))
            else:
                failure = _nameless(error)
        if failure is not None:
            raise failure
        if not_regular:
            raise BackupError("a backup file must be a regular file")
        return cls.from_bytes(data)

    def to_firmware_zip(
        self,
        *,
        kinds: Collection[BackupKind] | None = None,
        system: bool = False,
        wifi_password: SecretStr | str | None = None,
    ) -> "FirmwareExport":
        """Return the backup as the ZIP file that the clock restores itself.

        The file has the layout of the backup that the web UI of a clock makes,
        which ``maintenance.restore`` sends to ``POST /api/v1/restore``: stored
        entries, ``manifest.json`` first, and the names of the clock, such as
        ``config/settings.json`` and ``SCRIPTS/<script>.ax``. ``kinds`` limits
        the file to some kinds, as for ``create_backup``. The system
        configuration and the Wi-Fi are in it only with ``system=True``. The
        Wi-Fi goes into ``config/wifi.json`` only with its password, which is
        ``wifi_password`` if it is given and else the one of the backup; without
        one it is left out with the warning ``wifi_without_password``, so that a
        restored clock is not left without a network that it can join.

        What the clock would skip, or what cannot be mapped, is left out and
        counted in ``FirmwareExport.warnings``: the switch of a login that is
        switched on without its password (``login_without_password``, the name
        of the user is kept), a script host without its key
        (``script_host_without_key``), a JSON entry over 64 KiB or links of
        icons over 16 KiB or 64 links (``too_large``), a link of an icon with a
        name that the clock cannot link or with the icon of an earlier link
        (``name_not_portable``), a link with a hub, a slug or a checksum that
        the clock refuses (``invalid_link``), a script without its source
        (``script_without_source``) and a script with a key in both its
        settings and its data (``store_key_conflict``, the setting is kept).
        Nothing is sent to a clock and nothing is written.

        ``ValueError`` is raised for ``kinds`` that is a ``str``, empty or holds
        a value that is no kind, for a ``system`` that is no ``bool``, for a
        ``wifi_password`` that is empty or neither a ``str`` nor a
        ``SecretStr``, and for a ``wifi_password`` without ``system=True``. An
        entry that cannot be sent raises
        ``BackupFormatError`` with the reason ``"bad_content"``. No message
        holds a name or a value.
        """
        wanted = check_kinds(kinds)
        if not isinstance(system, bool):
            raise ValueError("system must be a bool")  # noqa: TRY004
        password = _check_wifi_password(wifi_password)
        if password is not None and not system:
            raise ValueError("wifi_password needs system=True")
        # Imported here: the export checks the backup as a restore does, and the
        # module of the restore imports this one.
        from awtrixng._backup_firmware import export_firmware

        return export_firmware(
            self,
            wanted if system else wanted - {"system"},
            wifi_password=password,
        )

    def __repr__(self) -> str:
        return (
            f"Backup(platform={self._meta.platform!r}, "
            f"entries={len(self._files)}, "
            f"contains_secrets={self._meta.contains_secrets})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Backup):
            return NotImplemented
        return self._meta == other._meta and self._files == other._files

    __hash__ = None  # type: ignore[assignment]

    def __reduce_ex__(self, protocol: Any) -> NoReturn:
        raise TypeError("a Backup cannot be pickled or copied: it can hold secrets")


class FirmwareExport:
    """A backup in the format that the clock restores, which ``to_firmware_zip`` returns.

    ``data`` is the ZIP file, which ``maintenance.restore`` sends to the clock,
    ``categories`` the categories of the web UI that it holds (such as
    ``"settings"`` and ``"icons"``), and ``warnings`` what was left out, as
    codes with counts. ``contains_secrets`` is true if the file holds the
    password of the Wi-Fi or a password or key of the system configuration.
    The four values cannot be changed.

    **The data is sensitive** in the same way as the backup that it was made
    from: scripts and radio stations can hold credentials whatever
    ``contains_secrets`` says. ``repr`` shows no data, and an export cannot be
    pickled or copied by ``copy``.
    """

    __slots__ = ("_categories", "_contains_secrets", "_data", "_warnings")

    def __init__(
        self,
        *,
        data: bytes,
        categories: tuple[str, ...],
        warnings: tuple[BackupWarning, ...],
        contains_secrets: bool,
    ) -> None:
        self._data = data
        self._categories = categories
        self._warnings = warnings
        self._contains_secrets = contains_secrets

    @property
    def data(self) -> bytes:
        """The ZIP file, which holds secrets if ``contains_secrets`` is true."""
        return self._data

    @property
    def categories(self) -> tuple[str, ...]:
        """The categories of the web UI that the file holds, in its order."""
        return self._categories

    @property
    def warnings(self) -> tuple[BackupWarning, ...]:
        """What was left out, as codes with counts."""
        return self._warnings

    @property
    def contains_secrets(self) -> bool:
        """Whether the file holds a password of the Wi-Fi or of the system."""
        return self._contains_secrets

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> None:
        """Write the file to ``path``, which only its owner can read.

        The file is written as ``Backup.save`` writes one: with the rights
        ``0600``, beside its final place and then moved there. An existing file
        raises ``FileExistsError`` unless ``overwrite`` is ``True``, and a target
        that is a link raises ``BackupError``. ``ValueError`` is raised for a
        ``path`` that is neither a ``str`` nor a path and for an ``overwrite``
        that is no ``bool``. Problems of the file system raise the usual
        ``OSError`` subclass, without the path in the message.
        """
        _save(self._data, path, overwrite)

    def __repr__(self) -> str:
        return (
            f"FirmwareExport(categories={self._categories!r}, "
            f"warnings={self._warnings!r}, "
            f"contains_secrets={self._contains_secrets})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FirmwareExport):
            return NotImplemented
        return (
            self._data == other._data
            and self._categories == other._categories
            and self._warnings == other._warnings
            and self._contains_secrets == other._contains_secrets
        )

    __hash__ = None  # type: ignore[assignment]

    def __reduce_ex__(self, protocol: Any) -> NoReturn:
        raise TypeError(
            "a FirmwareExport cannot be pickled or copied: it can hold secrets"
        )
