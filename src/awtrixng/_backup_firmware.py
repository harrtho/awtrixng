"""The backup ZIP file of the clock, written from a backup of this library.

Nothing here does I/O. By the upstream description, the clock restores a ZIP
file that its web UI makes, with ``POST /api/v1/restore``. It reads the file in
one pass from the front: every entry is stored without compression and has its
sizes in its local header, and the first entry is ``manifest.json``, which
names the app ``awtrix-ng`` and the backup format 1. The other entries have
fixed names, such as ``config/settings.json`` and ``ICONS/<file>``.

The limits are those that the clock applies: 4 KiB for the manifest, 64 KiB for
each JSON entry of the settings, the configuration, the order of the apps and
the stations, and 16 KiB and 64 links for the links of the icons. The upstream
description names no limit for the whole file.
"""

import io
import json
import stat
import zipfile
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Final

from awtrixng._backup_restore import Prepared
from awtrixng._requests.apps import set_app_order
from awtrixng._requests.audio import replace_stations
from awtrixng._requests.base import encode_json
from awtrixng._requests.settings import update_settings
from awtrixng.models.backup import BackupKind, BackupWarning

APP: Final = "awtrix-ng"
BACKUP_FORMAT: Final = 1
MANIFEST: Final = "manifest.json"
MAX_MANIFEST_BYTES: Final = 4096
# A JSON entry of the settings, the system configuration, the Wi-Fi, the order
# of the apps or the radio stations. The clock skips a larger one.
MAX_METADATA_BYTES: Final = 64 * 1024
MAX_ICON_ORIGINS_BYTES: Final = 16 * 1024
MAX_ICON_ORIGINS: Final = 64
# The clock refuses the whole file for an entry name of more bytes.
MAX_NAME_BYTES: Final = 512
WIFI: Final = "config/wifi.json"
SYSTEM: Final = "config/system.json"
SETTINGS: Final = "config/settings.json"
ICON_ORIGINS: Final = "config/icon-origins.json"
APP_LOOP: Final = "apploop.json"
RADIO: Final = "radio.json"
# The categories of the web UI, in the order in which it lists them.
CATEGORIES: Final = (
    "wifi",
    "settings",
    "icons",
    "melodies",
    "palettes",
    "mp3",
    "radio",
    "scripts",
    "apporder",
)
# The parts of a backup of the clock in the order of the web UI, and the
# category of the web UI that each of them belongs to.
_SECTIONS: Final = (
    ("apploop", "apporder"),
    ("wifi", "wifi"),
    ("system", "settings"),
    ("settings", "settings"),
    ("icons", "icons"),
    ("icon_origins", "icons"),
    ("melodies", "melodies"),
    ("palettes", "palettes"),
    ("mp3", "mp3"),
    ("radio", "radio"),
    ("scripts", "scripts"),
    ("sounds", "scripts"),
)
# The kinds of files of a backup, by their folder, which is the same in both
# formats.
_FOLDERS: Final[tuple[tuple[BackupKind, str], ...]] = (
    ("icons", "ICONS"),
    ("melodies", "MELODIES"),
    ("palettes", "PALETTES"),
    ("mp3", "MP3"),
)
# The same time and mode as the backup of this library, so that the same backup
# gives the same bytes.
_ENTRY_TIME: Final = (1980, 1, 1, 0, 0, 0)
_FILE_MODE: Final = (stat.S_IFREG | 0o600) << 16
_UNIX: Final = 3


def firmware_manifest(created_at: datetime, categories: Sequence[str]) -> bytes:
    """Return the manifest of a backup of the clock.

    It names the app, the backup format, the time of ``created_at`` in UTC and to
    the second, and the categories of the web UI that the file holds. It names no
    clock. ``ValueError`` is raised for a manifest of more than 4096 bytes, which
    the clock refuses.
    """
    document = {
        "app": APP,
        "backupFormat": BACKUP_FORMAT,
        "createdAt": created_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "categories": list(categories),
    }
    content = json.dumps(document, separators=(",", ":")).encode()
    if len(content) > MAX_MANIFEST_BYTES:
        raise ValueError("the manifest is larger than the clock takes")
    return content


def write_stored_archive(
    manifest: bytes, entries: Iterable[tuple[str, bytes]]
) -> bytes:
    """Return a ZIP archive of stored entries, with ``manifest`` as the first one.

    The entries follow in their order. Every entry has its sizes and its CRC-32
    in its local header, so no data descriptor, no extra field, a fixed time and
    the mode of a regular file with the rights ``0600``. ``ValueError`` is raised
    for a name that is empty, longer than 512 bytes, holds a NUL or a backslash,
    or is the name of the manifest or of an earlier entry. The message names the
    rule and never the name.
    """
    output = io.BytesIO()
    seen = {MANIFEST}
    # A seekable output, so that the sizes go into the local header.
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        _add(archive, MANIFEST, manifest)
        for name, content in entries:
            if not name or len(name.encode()) > MAX_NAME_BYTES:
                raise ValueError("an entry name must be 1 to 512 bytes")
            # Checked before ``ZipInfo``, which cuts a name at a NUL and turns a
            # backslash into a slash on Windows, so the stored name would differ.
            if "\x00" in name or "\\" in name:
                raise ValueError("an entry name must not hold a NUL or a backslash")
            if name in seen:
                raise ValueError("an entry name must not come twice")
            seen.add(name)
            _add(archive, name, content)
    return output.getvalue()


def _add(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    info = zipfile.ZipInfo(name, _ENTRY_TIME)
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = _UNIX
    info.external_attr = _FILE_MODE
    archive.writestr(info, content)


@dataclass
class FirmwareMapping:
    """The entries of a backup of the clock, and what could not be mapped.

    ``entries`` are the entries after the manifest, in the order of the web UI,
    and ``categories`` the categories of the web UI that they belong to, in its
    order. ``warnings`` count what was left out, by kind and code, and name no
    entry. ``repr`` shows no entry.
    """

    entries: list[tuple[str, bytes]] = field(default_factory=list, repr=False)
    categories: list[str] = field(default_factory=list)
    warnings: list[BackupWarning] = field(default_factory=list)


class _Mapping:
    """The entries mapped so far, by part, and the warnings."""

    def __init__(self) -> None:
        self.parts: dict[str, list[tuple[str, bytes]]] = {
            part: [] for part, _ in _SECTIONS
        }
        self.warnings: Counter[tuple[BackupKind, str]] = Counter()

    def __repr__(self) -> str:
        return f"_Mapping(entries={sum(len(part) for part in self.parts.values())})"

    def warn(self, kind: BackupKind, code: str, count: int = 1) -> None:
        self.warnings[(kind, code)] += count

    def put(self, part: str, name: str, content: bytes) -> None:
        self.parts[part].append((name, content))

    def put_json(self, part: str, kind: BackupKind, name: str, content: bytes) -> None:
        """Keep a JSON entry, unless it is larger than the clock takes.

        A larger one is left out and counted as the warning ``too_large``, as
        the clock would skip it.
        """
        if len(content) > MAX_METADATA_BYTES:
            self.warn(kind, "too_large")
            return
        self.put(part, name, content)

    def result(self) -> FirmwareMapping:
        entries: list[tuple[str, bytes]] = []
        categories: list[str] = []
        for part, category in _SECTIONS:
            entries.extend(self.parts[part])
            if self.parts[part] and category not in categories:
                categories.append(category)
        return FirmwareMapping(
            entries=entries,
            categories=[name for name in CATEGORIES if name in categories],
            warnings=[
                BackupWarning(kind=kind, code=code, count=count)
                for (kind, code), count in self.warnings.items()
            ],
        )


def _map_settings(mapping: _Mapping, prepared: Prepared) -> None:
    """Map the settings to the body that ``PATCH /api/v1/settings`` would get.

    The clock takes the file as the whole settings: a key that it lacks goes
    back to its default.
    """
    if prepared.settings is None:
        return
    body = update_settings(prepared.settings).json_body
    mapping.put_json("settings", "settings", SETTINGS, encode_json(body))


def _map_app_order(mapping: _Mapping, prepared: Prepared) -> None:
    if prepared.app_order is None:
        return
    disabled, order = prepared.app_order
    body = set_app_order(disabled, order).json_body
    mapping.put_json("apploop", "app_order", APP_LOOP, encode_json(body))


def _map_stations(mapping: _Mapping, prepared: Prepared) -> None:
    """Map the stations to the list that replaces those of the clock."""
    if prepared.stations is None:
        return
    body = replace_stations(prepared.stations).json_body
    mapping.put_json("radio", "radio_stations", RADIO, encode_json(body))


def _map_files(mapping: _Mapping, prepared: Prepared, wanted: Collection[str]) -> None:
    """Map the files of the four folders, under the same names."""
    for kind, folder in _FOLDERS:
        if kind not in wanted:
            continue
        for name, content in prepared.files.get(kind, {}).items():
            mapping.put(kind, f"{folder}/{name}", content)


def map_entries(prepared: Prepared, wanted: Collection[str]) -> FirmwareMapping:
    """Map what a backup holds for the kinds in ``wanted`` to a backup of the clock.

    ``prepared`` is what ``prepare`` checked, so every part can be sent. What
    the clock would skip is left out and counted as a warning instead.
    """
    mapping = _Mapping()
    if "settings" in wanted:
        _map_settings(mapping, prepared)
    if "app_order" in wanted:
        _map_app_order(mapping, prepared)
    if "radio_stations" in wanted:
        _map_stations(mapping, prepared)
    _map_files(mapping, prepared, wanted)
    return mapping.result()
