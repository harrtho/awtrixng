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
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Final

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
