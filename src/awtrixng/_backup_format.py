"""The ZIP format of a backup of this library, written and read with bounds.

Nothing here does I/O on a clock or on a file. A backup is a ZIP archive whose
first entry is ``manifest.json``. The manifest names the format, which is
``awtrixng-backup``, and lists every other entry with its size and SHA-256.

The reader never trusts the archive: it refuses what the writer never produces
before it reads any content, and it reads every entry with a limit, whatever the
archive declares. The errors name the kind of the problem and never a name or a
value of the archive. The names of the entries are judged as they are stored,
because ``zipfile`` rewrites the name that it reports: it cuts it at a NUL,
turns the separator of the system into ``/`` and takes a Unicode path field.
"""

import hashlib
import io
import json
import re
import stat
import zipfile
import zlib
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from awtrixng._requests.files import check_file_name
from awtrixng.exceptions import BackupFormatError
from awtrixng.models.backup import (
    BACKUP_KINDS,
    BackupDescription,
    BackupKind,
    BackupSkipped,
    BackupWarning,
)
from awtrixng.models.names import check_app_name

FORMAT: Final = "awtrixng-backup"
FORMAT_VERSION: Final = 1
MANIFEST: Final = "manifest.json"
# The most entries besides the manifest. The clock holds far fewer files.
MAX_ENTRIES: Final = 4096
# The clock takes a file of up to 8 MiB, so this leaves room for what it grows to.
MAX_ENTRY_BYTES: Final = 16 * 1024 * 1024
# Everything together, uncompressed. The storage of the clocks is smaller.
MAX_TOTAL_BYTES: Final = 64 * 1024 * 1024
# 4096 entries with the longest names and their checksums fit in this.
MAX_MANIFEST_BYTES: Final = 2 * 1024 * 1024
# The archive as it is read. A stored entry takes its own size, and every other
# entry takes less than that, so this is the total plus the framing.
MAX_ARCHIVE_BYTES: Final = MAX_TOTAL_BYTES + 16 * 1024 * 1024
# The most notes of the kinds that a backup lacks: one for each kind.
MAX_SKIPPED: Final = len(BACKUP_KINDS)
# The most notes of what was left out inside a kind. The docstring of
# ``Backup`` repeats the number.
MAX_WARNINGS: Final = 64
# The longest name of a file in a backup. The clock stores names up to 255 bytes.
_MAX_NAME_CHARACTERS: Final = 128
_FILE_FOLDERS: Final[Mapping[str, BackupKind]] = {
    "ICONS": "icons",
    "MELODIES": "melodies",
    "PALETTES": "palettes",
    "MP3": "mp3",
}
_SINGLE_ENTRIES: Final[Mapping[str, BackupKind]] = {
    "settings.json": "settings",
    "system.json": "system",
    "apploop.json": "app_order",
    "radio.json": "radio_stations",
    "icon-origins.json": "icon_origins",
}
_MP3_FILE: Final = re.compile(r"[A-Za-z0-9_-]{1,32}\.mp3")
_SCRIPT_FILES: Final = frozenset({"source.ax", "config.json", "data.json"})
_TEXT: Final = r"^[\x20-\x7e]{1,64}$"
_TIME: Final = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
# The time that the entries of an archive are written with, so that the same
# backup gives the same bytes.
_ENTRY_TIME: Final = (1980, 1, 1, 0, 0, 0)
_FILE_MODE: Final = (stat.S_IFREG | 0o600) << 16
_UNIX: Final = 3
_ENCRYPTED: Final = 0x1


@dataclass(frozen=True, slots=True)
class BackupMeta:
    """What a backup says about itself, without its entries."""

    created_at: datetime
    library_version: str
    platform: str
    firmware_version: str
    contains_secrets: bool
    skipped: tuple[BackupSkipped, ...]
    warnings: tuple[BackupWarning, ...]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    name: str
    size: int = Field(ge=0, le=MAX_ENTRY_BYTES)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class _Manifest(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        alias_generator=to_camel,
        validate_by_name=True,
        hide_input_in_errors=True,
    )

    format: str
    format_version: int
    created_at: str = Field(pattern=_TIME.pattern)
    library_version: str = Field(pattern=_TEXT)
    platform: str = Field(pattern=_TEXT)
    firmware_version: str = Field(pattern=_TEXT)
    contains_secrets: bool
    entries: list[_Record] = Field(max_length=MAX_ENTRIES)
    skipped: list[BackupSkipped] = Field(max_length=MAX_SKIPPED)
    warnings: list[BackupWarning] = Field(max_length=MAX_WARNINGS)


def entry_kind(name: str) -> BackupKind | None:
    """Return the kind of data that the entry ``name`` holds, or ``None``.

    ``None`` is the answer for every name that a backup never has, so this is the
    allow-list of the format: the five fixed names, a file of ``ICONS``,
    ``MELODIES``, ``PALETTES`` or ``MP3`` with a name that the clock and this
    library can send again, and the four kinds of file of a script under
    ``scripts/<script>/``.
    """
    if not isinstance(name, str) or len(name) > 3 * _MAX_NAME_CHARACTERS:
        return None
    if name in _SINGLE_ENTRIES:
        return _SINGLE_ENTRIES[name]
    parts = name.split("/")
    if len(parts) == 2 and parts[0] in _FILE_FOLDERS:
        folder, file_name = parts
        return _FILE_FOLDERS[folder] if is_file_name(file_name, folder) else None
    if len(parts) == 3 and parts[0] == "scripts":
        return "scripts" if _is_script(parts[1]) and parts[2] in _SCRIPT_FILES else None
    if len(parts) == 4 and parts[0] == "scripts" and parts[2] == "sounds":
        valid = _is_script(parts[1]) and _MP3_FILE.fullmatch(parts[3]) is not None
        return "scripts" if valid else None
    return None


def is_sound_name(name: str) -> bool:
    """Tell whether ``name`` can be the file of a sound of a script, with ``.mp3``."""
    return _MP3_FILE.fullmatch(name) is not None


def is_script_name(name: str) -> bool:
    """Tell whether ``name`` can be the name of a script in a backup."""
    return _is_script(name)


def is_file_name(name: str, folder: str) -> bool:
    """Tell whether ``name`` can be the name of a file in ``folder`` of a backup.

    ``folder`` is ``ICONS``, ``MELODIES``, ``PALETTES`` or ``MP3``. The rule is the
    one that the library applies to a name that it sends, so that what a backup
    holds can be uploaded again.
    """
    if len(name) > _MAX_NAME_CHARACTERS:
        return False
    try:
        check_file_name(name, "/" + folder)
    except ValueError:
        return False
    return True


def _is_script(name: str) -> bool:
    try:
        check_app_name(name)
    except ValueError:
        return False
    return True


def _check_files(files: Mapping[str, bytes]) -> None:
    """Raise ``ValueError`` unless the entries are within what a backup holds."""
    if len(files) > MAX_ENTRIES:
        raise ValueError("a backup holds at most 4096 entries")
    total = 0
    for name, content in files.items():
        if entry_kind(name) is None:
            raise ValueError("a backup entry has a name that a backup never has")
        if not isinstance(content, bytes):
            raise ValueError("the content of a backup entry must be bytes")  # noqa: TRY004
        if len(content) > MAX_ENTRY_BYTES:
            raise ValueError("a backup entry is larger than a backup takes")
        total += len(content)
    if total > MAX_TOTAL_BYTES:
        raise ValueError("the entries of a backup are larger than a backup takes")


def check_entries(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """Return a copy of ``files``, or raise ``ValueError``.

    The message names the rule that was broken and never a name or content.
    """
    _check_files(files)
    return dict(files)


def _format_time(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _manifest_bytes(meta: BackupMeta, files: Mapping[str, bytes]) -> bytes:
    document = {
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "createdAt": _format_time(meta.created_at),
        "libraryVersion": meta.library_version,
        "platform": meta.platform,
        "firmwareVersion": meta.firmware_version,
        "containsSecrets": meta.contains_secrets,
        "entries": [
            {
                "name": name,
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            for name, content in files.items()
        ],
        "skipped": [note.model_dump() for note in meta.skipped],
        "warnings": [note.model_dump() for note in meta.warnings],
    }
    return json.dumps(document, separators=(",", ":")).encode()


def write_archive(meta: BackupMeta, files: Mapping[str, bytes]) -> bytes:
    """Return the ZIP archive of a backup: the manifest first, then the entries.

    The same backup gives the same bytes. Every entry is deflated, has a fixed
    time and the mode of a regular file with the rights ``0600``.
    """
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in (
            (MANIFEST, _manifest_bytes(meta, files)),
            *files.items(),
        ):
            info = zipfile.ZipInfo(name, _ENTRY_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = _UNIX
            info.external_attr = _FILE_MODE
            archive.writestr(info, content)
    return output.getvalue()


def _read_entry(archive: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """Read one entry, never more than ``limit`` bytes.

    The size that the archive declares is checked against what is read, so that
    neither a lie about the size nor a compressed bomb is read in full.
    """
    failed = False
    content = b""
    try:
        with archive.open(info) as stream:
            content = stream.read(limit + 1)
    except (
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        RuntimeError,
        OSError,
        NotImplementedError,
    ):
        failed = True
    if failed:
        raise BackupFormatError("damaged_entry")
    if len(content) > limit or len(content) != info.file_size:
        raise BackupFormatError("entry_mismatch")
    return content


def _stored_name(info: zipfile.ZipInfo) -> str:
    """Return the name of an entry as the archive stores it.

    ``filename`` is the name after the clean-up of ``zipfile``, which differs
    between systems and versions of Python, so every name is judged by this one.
    """
    return info.orig_filename


def _check_infos(infos: list[zipfile.ZipInfo]) -> None:
    """Check the entries of the archive, before any content is read."""
    if not infos:
        raise BackupFormatError("manifest_missing")
    if len(infos) > MAX_ENTRIES + 1:
        raise BackupFormatError("too_many_entries")
    names = [_stored_name(info) for info in infos]
    if len(set(names)) != len(names):
        raise BackupFormatError("duplicate_entry")
    if names[0] != MANIFEST:
        raise BackupFormatError(
            "manifest_not_first" if MANIFEST in names else "manifest_missing"
        )
    total = 0
    for info, name in zip(infos, names, strict=True):
        if info.flag_bits & _ENCRYPTED:
            raise BackupFormatError("encrypted")
        mode = stat.S_IFMT(info.external_attr >> 16)
        # The mode counts only if the archive says that a Unix system wrote it. A
        # folder is a stored name that ends with "/", whatever zipfile reports.
        if (
            name.endswith("/")
            or (info.create_system == _UNIX and mode not in (0, stat.S_IFREG))
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        ):
            raise BackupFormatError("unsupported_entry")
        if name != MANIFEST and entry_kind(name) is None:
            raise BackupFormatError("bad_entry_name")
        limit = MAX_MANIFEST_BYTES if name == MANIFEST else MAX_ENTRY_BYTES
        total += info.file_size
        if info.file_size > limit or total > MAX_TOTAL_BYTES + MAX_MANIFEST_BYTES:
            raise BackupFormatError("too_large")


def _parse_manifest(content: bytes) -> _Manifest:
    document: object = None
    failed = False
    try:
        document = json.loads(content)
    except (ValueError, RecursionError):
        failed = True
    if failed or not isinstance(document, dict):
        raise BackupFormatError("bad_manifest")
    if document.get("format") != FORMAT:
        raise BackupFormatError("wrong_format")
    version = document.get("formatVersion")
    # A bool is an int in Python, and no version.
    if type(version) is not int or version != FORMAT_VERSION:
        raise BackupFormatError("unsupported_version")
    manifest: _Manifest | None = None
    try:
        manifest = _Manifest.model_validate(document)
    except ValidationError:
        pass
    if manifest is None:
        raise BackupFormatError("bad_manifest")
    return manifest


def read_archive(
    data: bytes | bytearray | memoryview,
) -> tuple[BackupMeta, dict[str, bytes]]:
    """Read the ZIP archive of a backup, and return what it says and its entries.

    ``BackupFormatError`` is raised for anything that is no backup of this
    library: data that is no ZIP archive, an archive with an entry that a backup
    never has or that is not the first manifest, an archive that is too large, a
    manifest of another format or version, and an entry whose size or SHA-256
    differs from the manifest. No limit is exceeded in memory, whatever the
    archive declares.
    """
    if len(data) > MAX_ARCHIVE_BYTES:
        raise BackupFormatError("too_large")
    archive: zipfile.ZipFile | None = None
    try:
        archive = zipfile.ZipFile(io.BytesIO(bytes(data)))
    except (zipfile.BadZipFile, OSError, ValueError, EOFError):
        pass
    if archive is None:
        raise BackupFormatError("not_an_archive")
    with archive:
        infos = archive.infolist()
        _check_infos(infos)
        manifest = _parse_manifest(_read_entry(archive, infos[0], MAX_MANIFEST_BYTES))
        records = {record.name: record for record in manifest.entries}
        names = [_stored_name(info) for info in infos[1:]]
        if len(records) != len(manifest.entries) or set(names) != set(records):
            raise BackupFormatError("entry_mismatch")
        if sum(record.size for record in records.values()) > MAX_TOTAL_BYTES:
            raise BackupFormatError("too_large")
        files: dict[str, bytes] = {}
        for info in infos[1:]:
            record = records[_stored_name(info)]
            if info.file_size != record.size:
                raise BackupFormatError("entry_mismatch")
            content = _read_entry(archive, info, record.size)
            if hashlib.sha256(content).hexdigest() != record.sha256:
                raise BackupFormatError("entry_mismatch")
            files[_stored_name(info)] = content
    moment: datetime | None = None
    try:
        moment = datetime.strptime(manifest.created_at, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=UTC
        )
    except ValueError:
        pass
    if moment is None:
        raise BackupFormatError("bad_manifest")
    meta = BackupMeta(
        created_at=moment,
        library_version=manifest.library_version,
        platform=manifest.platform,
        firmware_version=manifest.firmware_version,
        contains_secrets=manifest.contains_secrets,
        skipped=tuple(manifest.skipped),
        warnings=tuple(manifest.warnings),
    )
    return meta, files


def item_counts(files: Mapping[str, bytes]) -> dict[BackupKind, int]:
    """Return the number of items of each kind, for what is held, as well as it reads.

    An entry that cannot be read as a list counts as one item. Nothing is sent and
    nothing is checked beyond that.
    """
    counts: Counter[BackupKind] = Counter()
    scripts: set[str] = set()
    for name, content in files.items():
        kind = entry_kind(name)
        if kind is None:
            continue
        if kind == "scripts":
            scripts.add(name.split("/")[1])
        elif kind in ("radio_stations", "icon_origins"):
            counts[kind] += _list_length(content)
        else:
            counts[kind] += 1
    if scripts:
        counts["scripts"] = len(scripts)
    return dict(counts)


def _list_length(content: bytes) -> int:
    try:
        document = json.loads(content)
    except (ValueError, RecursionError):
        return 1
    items = document.get("stations") if isinstance(document, dict) else document
    return len(items) if isinstance(items, list) and items else 1


def describe_archive(meta: BackupMeta, files: Mapping[str, bytes]) -> BackupDescription:
    """Return what a backup holds, without any content."""
    return BackupDescription(
        format_version=FORMAT_VERSION,
        created_at=meta.created_at,
        library_version=meta.library_version,
        platform=meta.platform,
        firmware_version=meta.firmware_version,
        contains_secrets=meta.contains_secrets,
        counts=item_counts(files),
        size_bytes=sum(len(content) for content in files.values()),
        skipped=meta.skipped,
        warnings=meta.warnings,
    )
