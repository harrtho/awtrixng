"""The parts of a backup of the library that are plain data."""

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
    ``"unreadable"`` for settings that a model of this library cannot hold,
    ``"platform_mismatch"`` for a system configuration of another platform, and
    ``"not_in_backup"`` for a kind that the backup does not hold. It never holds
    data of the clock.
    """

    kind: BackupKind
    reason: str = Field(pattern=r"^[a-z_]{1,32}$")


class BackupWarning(_BackupNote):
    """Something that a backup left out or took with care, counted by a code.

    ``code`` is a stable code made of lower case letters and underscores, such as
    ``"file_vanished"`` for a file that was listed and gone when it was read,
    ``"name_not_portable"`` for a file whose name this library cannot send again,
    ``"script_error"`` for a script that is stored with an error, and
    ``"too_large"`` for a file that is larger than a backup takes. ``count`` is
    the number of entries. It never holds a name or any other data.
    """

    kind: BackupKind
    code: str = Field(pattern=r"^[a-z_]{1,32}$")
    count: int = Field(ge=1, le=1_000_000)
