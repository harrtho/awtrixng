"""The parts of a backup of the library that are plain data."""

from datetime import datetime
from typing import Literal, TypeAlias, get_args

from pydantic import BaseModel, ConfigDict, Field

BackupKind: TypeAlias = Literal[
    "settings",
    "system",
    "app_order",
    "radio_stations",
    "icons",
    "icon_origins",
    "melodies",
    "palettes",
    "mp3",
    "scripts",
]
BACKUP_KINDS: tuple[str, ...] = get_args(BackupKind)


class _BackupNote(BaseModel):
    """Base of the notes: frozen, strict and without unknown keys."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class BackupSkipped(_BackupNote):
    """A kind of data that a backup or a restore left out as a whole.

    ``reason`` is a stable code made of lower case letters and underscores:
    ``"unsupported"`` for a clock whose platform or capabilities lack the data,
    ``"unavailable"`` for a clock that answered that it cannot give or take it
    now (scripts that run on a script host, or without scripting),
    ``"unreadable"`` for data that a model of this library cannot hold,
    ``"platform_mismatch"`` for a system configuration of another platform,
    ``"not_requested"`` for a system configuration that ``system=True`` was not
    given for, and ``"not_in_backup"`` for a kind that the backup does not hold.
    It never holds data of the clock.
    """

    kind: BackupKind
    reason: str = Field(pattern=r"^[a-z_]{1,32}$")


class BackupWarning(_BackupNote):
    """Something that a backup left out or took with care, counted by a code.

    ``code`` is a stable code made of lower case letters and underscores, such as
    ``"file_vanished"`` for a file that was listed and gone when it was read,
    ``"name_not_portable"`` for a file whose name this library cannot send again,
    ``"script_error"`` for a script that is stored with an error,
    ``"too_large"`` for a file that is larger than a backup takes,
    ``"invalid_link"`` for a link of an icon that ``Backup.to_firmware_zip``
    leaves out, as its hub, slug or checksum breaks the rules of the clock, and
    ``"not_persisted"`` for an entry of a restore that the clock applied but did
    not save. ``count`` is the number of entries, which for a script are its
    files and for the stations the one ``radio.json``: one script whose source
    and data were applied but not saved has the count 2 for ``"not_persisted"``,
    and stations that were not saved have the count 1, whatever their number. It
    never holds a name or any other data.
    """

    kind: BackupKind
    code: str = Field(pattern=r"^[a-z_]{1,32}$")
    count: int = Field(ge=1, le=1_000_000)


class BackupFailure(_BackupNote):
    """An entry of a backup that the clock did not take, when it was restored.

    ``reason`` is a stable code: ``"rejected"`` for an answer of the clock with an
    error, ``"invalid_response"`` for an answer that could not be read,
    ``"invalid"`` for an entry that this library refused to send, and
    ``"too_large"`` for an entry that the clock refused as too large. ``status``
    is the HTTP status of the answer, if there was one. ``name`` is the name of
    the entry in the backup, which is the name of a file or a script and so can
    hold what a person wrote: it is left out of ``repr`` and ``str``, and no
    message or log of this library holds it. It is a field all the same, so
    ``model_dump``, ``model_dump_json`` and pickling of a failure, and of a
    ``BackupRestoreResult`` or ``BackupRestoreError`` that holds it, include it.
    """

    kind: BackupKind
    reason: str = Field(pattern=r"^[a-z_]{1,32}$")
    status: int | None = None
    name: str | None = Field(default=None, repr=False)


class BackupDescription(_BackupNote):
    """What a backup holds, without any of its content.

    ``counts`` is the number of items of every kind that the backup holds: one for
    the settings, the system configuration and the order of the apps, the number
    of stations, of links of icons, of files and of scripts for the others (a
    count is 1 for an entry that cannot be read as a list). ``size_bytes`` is the
    size of all entries together, uncompressed. ``contains_secrets`` is true if the
    four secrets of the system configuration are in the backup, and says nothing
    about the rest: scripts and radio stations can hold credentials as well, so the
    whole backup is sensitive.
    """

    format_version: int
    created_at: datetime
    library_version: str
    platform: str
    firmware_version: str
    contains_secrets: bool
    counts: dict[BackupKind, int]
    size_bytes: int
    skipped: tuple[BackupSkipped, ...]
    warnings: tuple[BackupWarning, ...]


class BackupRestoreResult(_BackupNote):
    """What a restore of a backup did, or with ``dry_run`` would do.

    ``applied`` counts the items of each kind that the clock took (or, for a dry
    run, that would be sent). ``failures`` are the entries that the clock did not
    take, with the names of the entries (see ``BackupFailure``), and ``skipped`` the kinds that were left out as a whole, with a reason
    code. ``warnings`` count entries that were taken with care, by a code. The
    code ``"not_persisted"`` counts entries that the clock applied but did not
    save: they are active and counted in ``applied``, and a restart of the clock
    before the restore is repeated loses them. The warning counts entries, that
    is files, while ``applied`` counts scripts and stations: a script whose
    source, settings, data and one sound were not saved counts 1 in ``applied``
    and has the count 4 in the warning, and a ``radio.json`` with two stations
    counts 2 in ``applied`` and 1 in the warning.

    ``login_changed`` is true if the restored system configuration set the login
    of the clock (``auth_enabled``, ``auth_user`` or ``auth_pass``): the client
    that did the restore still holds the old login, which the clock may refuse
    from the next request on. ``wifi_changed`` is true if it set the Wi-Fi, the
    network address or the name of the clock, which can make the clock leave the
    address of the client. ``restart_needed`` is true if the system configuration
    was sent and the clock applied it, saved or not: by the upstream description
    it takes effect with a restart, which this library never does. All three say
    that something may have changed, not that it did, nor that it was saved.
    With the warning ``"not_persisted"``, repeat the restore before the restart,
    once the clock can save again.
    ``dry_run`` is true if nothing was sent. ``aborted`` is true if the restore
    was stopped before its end, which ``BackupRestoreError`` reports.
    """

    dry_run: bool
    applied: dict[BackupKind, int]
    failures: tuple[BackupFailure, ...] = ()
    skipped: tuple[BackupSkipped, ...] = ()
    warnings: tuple[BackupWarning, ...] = ()
    login_changed: bool = False
    wifi_changed: bool = False
    restart_needed: bool = False
    aborted: bool = False
