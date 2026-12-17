"""Builds the backup archives of the library for the tests, also hostile ones.

``make_archive`` writes the format of ``awtrixng.backup`` by hand, so that a test
can break one rule at a time: a manifest that lies, a name that a backup never
has, an entry that is a link. This module is only for the tests and is not part
of the library.
"""

import hashlib
import io
import json
import stat
import struct
import warnings
import zipfile
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from awtrixng import Backup

CREATED = datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC)
# The local header of a ZIP entry and its entry in the central directory.
_CENTRAL = b"PK\x01\x02"


def manifest_of(files: Mapping[str, bytes], **changes: Any) -> dict[str, Any]:
    """Return the manifest of ``files``, with the keys in ``changes`` replaced."""
    manifest: dict[str, Any] = {
        "format": "awtrixng-backup",
        "formatVersion": 1,
        "createdAt": "2026-12-17T09:30:15Z",
        "libraryVersion": "0.7.0",
        "platform": "linux",
        "firmwareVersion": "1.3.0",
        "containsSecrets": False,
        "entries": [
            {
                "name": name,
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            for name, content in files.items()
        ],
        "skipped": [],
        "warnings": [],
    }
    manifest.update(changes)
    return manifest


def make_archive(
    entries: Iterable[tuple[str, bytes]] = (),
    *,
    manifest: object | None = ...,
    manifest_first: bool = True,
    listed: Mapping[str, bytes] | None = None,
    mode: Mapping[str, int] | None = None,
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    """Return a ZIP archive with the ``entries``, which are pairs of a name and data.

    The manifest is the right one for ``listed``, which is the entries unless it
    is given. ``manifest`` replaces it, and ``None`` leaves it out. ``mode`` gives
    the Unix mode of an entry, ``flags`` the flag bits that are or-ed in.
    Duplicate names are written.
    """
    pairs = list(entries)
    if manifest is ...:
        manifest = manifest_of(dict(pairs) if listed is None else listed)
    output = io.BytesIO()
    with (
        warnings.catch_warnings(),
        zipfile.ZipFile(output, "w", compression) as archive,
    ):
        warnings.simplefilter("ignore")
        manifest_entry = (
            [("manifest.json", json.dumps(manifest).encode())]
            if manifest is not None
            else []
        )
        ordered = (
            [*manifest_entry, *pairs] if manifest_first else [*pairs, *manifest_entry]
        )
        for name, content in ordered:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = compression
            info.create_system = 3
            info.external_attr = (
                mode.get(name, stat.S_IFREG | 0o600) if mode else stat.S_IFREG | 0o600
            ) << 16
            archive.writestr(info, content)
    return output.getvalue()


def flagged(data: bytes, name: str, bits: int) -> bytes:
    """Return ``data`` with ``bits`` or-ed into the flags of the entry ``name``.

    Only the central directory is changed, which is where a reader takes them from.
    """
    position = _central_entry(data, name)
    old = struct.unpack_from("<H", data, position + 8)[0]
    return data[: position + 8] + struct.pack("<H", old | bits) + data[position + 10 :]


def _central_entry(data: bytes, name: str) -> int:
    encoded = name.encode()
    position = 0
    while (position := data.find(_CENTRAL, position)) >= 0:
        name_length = struct.unpack_from("<H", data, position + 28)[0]
        if data[position + 46 : position + 46 + name_length] == encoded:
            return position
        position += 4
    raise AssertionError("the entry is not in the archive")


def declared_size(data: bytes, name: str, size: int) -> bytes:
    """Return ``data`` with the uncompressed size of the entry ``name`` rewritten.

    Only the central directory is changed, which is where a reader takes the
    declared size from.
    """
    position = _central_entry(data, name)
    return data[: position + 24] + struct.pack("<I", size) + data[position + 28 :]


def a_backup(files: Mapping[str, bytes] | None = None, **changes: Any) -> Backup:
    """Return a backup of the platform ``linux`` with the entries ``files``.

    The keywords in ``changes`` replace the details of the backup.
    """
    details: dict[str, Any] = {
        "created_at": CREATED,
        "library_version": "0.7.0",
        "platform": "linux",
        "firmware_version": "1.3.0",
    }
    details.update(changes)
    return Backup({} if files is None else files, **details)
