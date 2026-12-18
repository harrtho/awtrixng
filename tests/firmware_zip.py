"""Reads the backup ZIP files that the clock restores, as the clock reads them.

By the upstream description, the clock reads a backup in one pass from the
front: it walks the local headers, takes no compression and no data
descriptor, and stops at the central directory, which it never reads.
``manifest.json`` has to come first and name the app ``awtrix-ng`` and the
backup format 1, or nothing is restored. This reader follows those rules with
its own code and does not use ``zipfile``, so that an archive that ``zipfile``
reads but the clock refuses is found. ``check_firmware_backup`` is strict on top
of that: it refuses every entry name that the clock does not know, and the
entries that the clock would skip as too large, and links of icons that the
clock would skip. This module is only for the tests and is not part of the
library.
"""

import json
import re
import struct
import zlib
from dataclasses import dataclass, field

_LOCAL = 0x04034B50
_CENTRAL = 0x02014B50
_END = 0x06054B50
# The fixed part of a local header: the signature, the version, the flags, the
# method, the time, the date, the CRC-32, the two sizes and the two lengths.
_HEADER = struct.Struct("<IHHHHHIIIHH")
_DATA_DESCRIPTOR = 0x0008
_MAX_NAME_BYTES = 512
_MAX_EXTRA_BYTES = 4096
MANIFEST = "manifest.json"
MAX_MANIFEST_BYTES = 4096
MAX_METADATA_BYTES = 64 * 1024
MAX_ICON_ORIGINS_BYTES = 16 * 1024
_METADATA = frozenset(
    {
        "config/wifi.json",
        "config/system.json",
        "config/settings.json",
        "apploop.json",
        "radio.json",
    }
)
_ICON_ORIGINS = "config/icon-origins.json"
_FOLDER_FILE = re.compile(r"(?:ICONS|MELODIES|PALETTES|MP3)/[^/]+")
_SCRIPT_FILE = re.compile(r"SCRIPTS/[^/]+\.(?:ax|store\.json)")
_SCRIPT_SOUND = re.compile(r"SCRIPTS/[^/]+/[^/]+\.mp3")
_MAX_ICON_ORIGINS = 64
_LINK_KEYS = ("name", "hub", "slug", "sha256")
_LINK_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}\.(gif|jpg)")
_LINK_SLUG = re.compile(r"[a-z0-9_-]{1,32}")
_LINK_SHA256 = re.compile(r"[0-9a-f]{64}")
# A hub: https, a host of letters, digits, dots and hyphens, an optional port,
# and a path of letters, digits and ``/._-`` that ends in ``/icons/``.
_LINK_HUB = re.compile(
    r"https://(?P<host>[A-Za-z0-9.-]+)(?::(?P<port>[0-9]{1,5}))?"
    r"(?P<path>/[A-Za-z0-9/._-]*)"
)


class FirmwareZipError(Exception):
    """An archive that the clock refuses as a whole, with a code in ``reason``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class LocalEntry:
    """One entry as its local header describes it, with its data."""

    name: str
    data: bytes = field(repr=False)
    crc_ok: bool


@dataclass(frozen=True)
class FirmwareBackup:
    """What a backup that the clock takes holds.

    ``entries`` holds every entry after the manifest, in the order of the
    archive. ``crc_mismatches`` names the entries whose CRC-32 is wrong, which
    the clock skips with a warning.
    """

    manifest: dict[str, object] = field(repr=False)
    entries: dict[str, bytes] = field(repr=False)
    crc_mismatches: tuple[str, ...] = field(repr=False)

    def json(self, name: str) -> object:
        """Return the JSON of the entry ``name``."""
        return json.loads(self.entries[name])


def read_local_entries(data: bytes) -> list[LocalEntry]:
    """Walk the local headers of ``data`` from the front and return the entries.

    The walk ends at the first record of the central directory, at the end of
    the central directory, or at the end of the data if that falls between two
    entries. ``FirmwareZipError`` is raised for what the clock refuses as a
    whole: another signature, a data descriptor, a compressed entry, a name of
    no or more than 512 bytes, an extra field of more than 4096 bytes, and an
    archive that ends inside an entry.
    """
    entries: list[LocalEntry] = []
    position = 0
    while position < len(data):
        if len(data) - position < 4:
            raise FirmwareZipError("truncated")
        (signature,) = struct.unpack_from("<I", data, position)
        if signature in (_CENTRAL, _END):
            return entries
        if signature != _LOCAL:
            raise FirmwareZipError("not_a_zip")
        if len(data) - position < _HEADER.size:
            raise FirmwareZipError("truncated")
        (_, _, flags, method, _, _, crc, size, _, name_length, extra_length) = (
            _HEADER.unpack_from(data, position)
        )
        if flags & _DATA_DESCRIPTOR:
            raise FirmwareZipError("data_descriptor")
        if method != 0:
            raise FirmwareZipError("compressed")
        if not 0 < name_length <= _MAX_NAME_BYTES:
            raise FirmwareZipError("bad_name_length")
        if extra_length > _MAX_EXTRA_BYTES:
            raise FirmwareZipError("bad_extra_length")
        start = position + _HEADER.size + name_length + extra_length
        end = start + size
        if end > len(data):
            raise FirmwareZipError("truncated")
        name = data[position + _HEADER.size : position + _HEADER.size + name_length]
        content = data[start:end]
        entries.append(
            LocalEntry(
                name=name.decode("utf-8", "replace"),
                data=content,
                crc_ok=zlib.crc32(content) == crc,
            )
        )
        position = end
    return entries


def is_known_name(name: str) -> bool:
    """Tell whether the clock knows the entry ``name`` of a backup."""
    if ".." in name:
        return False
    return (
        name in _METADATA
        or name == _ICON_ORIGINS
        or any(
            pattern.fullmatch(name) is not None
            for pattern in (_FOLDER_FILE, _SCRIPT_FILE, _SCRIPT_SOUND)
        )
    )


def _is_link_hub(hub: str) -> bool:
    found = _LINK_HUB.fullmatch(hub)
    if found is None or not 16 <= len(hub) <= 240 or not hub.endswith("/icons/"):
        return False
    host, port, path = found["host"], found["port"], found["path"]
    return (
        not host.startswith((".", "-"))
        and not host.endswith((".", "-"))
        and ".." not in host
        and (port is None or 1 <= int(port) <= 65535)
        and not any(part in path for part in ("//", "/../", "/./"))
    )


def is_valid_link(link: object) -> bool:
    """Tell whether the clock takes ``link`` as one record of the links of icons.

    A record is an object with the four texts ``name``, ``hub``, ``slug`` and
    ``sha256``: the name of a ``.gif`` or ``.jpg`` icon of 1 to 32 letters,
    digits, ``_`` and ``-`` before the extension, an ``https://`` hub of 16 to
    240 characters that ends in ``/icons/``, a slug of 1 to 32 lower case
    letters, digits, ``_`` and ``-``, and 64 lower case hexadecimal digits.
    """
    if not isinstance(link, dict) or not all(
        isinstance(link.get(key), str) for key in _LINK_KEYS
    ):
        return False
    return (
        _LINK_NAME.fullmatch(link["name"]) is not None
        and _is_link_hub(link["hub"])
        and _LINK_SLUG.fullmatch(link["slug"]) is not None
        and _LINK_SHA256.fullmatch(link["sha256"]) is not None
    )


def _check_icon_origins(data: bytes) -> None:
    try:
        document = json.loads(data)
    except ValueError:
        raise FirmwareZipError("bad_icon_origins") from None
    links = document.get("icons") if isinstance(document, dict) else None
    if (
        not isinstance(links, list)
        or len(links) > _MAX_ICON_ORIGINS
        or not all(is_valid_link(link) for link in links)
        or len({link["name"] for link in links}) != len(links)
    ):
        raise FirmwareZipError("bad_icon_origins")


def _manifest(entries: list[LocalEntry]) -> dict[str, object]:
    if not entries or entries[0].name != MANIFEST:
        names = [entry.name for entry in entries]
        raise FirmwareZipError(
            "manifest_not_first" if MANIFEST in names else "manifest_missing"
        )
    first = entries[0]
    if len(first.data) > MAX_MANIFEST_BYTES:
        raise FirmwareZipError("manifest_too_large")
    if not first.crc_ok:
        raise FirmwareZipError("manifest_crc")
    try:
        document = json.loads(first.data)
    except ValueError:
        raise FirmwareZipError("bad_manifest") from None
    if not isinstance(document, dict):
        raise FirmwareZipError("bad_manifest")
    if document.get("app") != "awtrix-ng":
        raise FirmwareZipError("wrong_app")
    version = document.get("backupFormat")
    if type(version) is not int or version != 1:
        raise FirmwareZipError("unsupported_format")
    return document


def check_firmware_backup(data: bytes) -> FirmwareBackup:
    """Read a backup as the clock does, and refuse what the clock would not take.

    Besides the rules of ``read_local_entries`` and of the manifest, an entry
    name that the clock does not know, a name that comes twice, and a JSON entry
    over the size that the clock takes (64 KiB, and 16 KiB for the links of the
    icons) raise ``FirmwareZipError``, as an export of the library never has
    them. So do links of icons that the clock would skip: more than 64, a link
    that ``is_valid_link`` refuses, or two links of one icon. An entry whose
    CRC-32 is wrong is named in ``crc_mismatches``.
    """
    entries = read_local_entries(data)
    manifest = _manifest(entries)
    kept: dict[str, bytes] = {}
    mismatches: list[str] = []
    for entry in entries[1:]:
        if entry.name in kept or entry.name == MANIFEST:
            raise FirmwareZipError("duplicate_entry")
        if not is_known_name(entry.name):
            raise FirmwareZipError("unknown_entry")
        limit = (
            MAX_ICON_ORIGINS_BYTES
            if entry.name == _ICON_ORIGINS
            else MAX_METADATA_BYTES
            if entry.name in _METADATA
            else None
        )
        if limit is not None and len(entry.data) > limit:
            raise FirmwareZipError("metadata_too_large")
        if entry.name == _ICON_ORIGINS:
            _check_icon_origins(entry.data)
        if not entry.crc_ok:
            mismatches.append(entry.name)
        kept[entry.name] = entry.data
    return FirmwareBackup(
        manifest=manifest, entries=kept, crc_mismatches=tuple(mismatches)
    )
