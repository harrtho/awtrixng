"""A backup of a clock that this library makes and reads itself."""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any, NoReturn

from awtrixng._backup_format import (
    BackupMeta,
    check_entries,
    read_archive,
    write_archive,
)
from awtrixng.models.backup import BackupSkipped, BackupWarning

_TEXT_MAX = 64


def _check_text(value: object, what: str) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= _TEXT_MAX
        or any(not " " <= char <= "~" for char in value)
    ):
        raise ValueError(f"{what} must be 1 to 64 printable ASCII characters")
    return value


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

    **A backup can hold secrets.** The data of scripts can hold tokens, and the
    system configuration holds the passwords of the clock if the backup was made
    with ``include_secrets=True``, in plain text and without encryption. Treat
    the data of a backup like a password file. ``repr``, ``str`` and the errors
    of this library show the numbers of entries and never a name or content, and
    a backup cannot be pickled or copied by ``copy``, as that would write the
    content somewhere without notice.

    The constructor checks the names and the sizes of the entries by the rules of
    the format and raises ``ValueError`` for what a backup never holds, with a
    message that names the rule and never a name or content. It is meant for
    ``create_backup`` and ``from_bytes``, and a backup that is made by hand has
    to follow the names of the entries of the format.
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
            skipped=tuple(skipped),
            warnings=tuple(warnings),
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
        """Whether the backup holds secrets that were asked for, in plain text."""
        return self._meta.contains_secrets

    @property
    def skipped(self) -> tuple[BackupSkipped, ...]:
        """The kinds of data that the backup lacks, each with a reason code."""
        return self._meta.skipped

    @property
    def warnings(self) -> tuple[BackupWarning, ...]:
        """What was left out inside a kind, as codes with counts."""
        return self._meta.warnings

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
