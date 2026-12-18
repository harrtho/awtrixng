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
import zlib
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

import pytest

from awtrixng import Backup

CREATED = datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC)
# The local header of a ZIP entry and its entry in the central directory.
_LOCAL = b"PK\x03\x04"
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
    extra: Mapping[str, bytes] | None = None,
) -> bytes:
    """Return a ZIP archive with the ``entries``, which are pairs of a name and data.

    The manifest is the right one for ``listed``, which is the entries unless it
    is given. ``manifest`` replaces it, and ``None`` leaves it out. ``mode`` gives
    the Unix mode of an entry and ``extra`` the extra field of an entry; flag
    bits are set by ``flagged``. Duplicate names are written. Every name is
    stored exactly as it is given: the clean-up of ``zipfile``, which cuts a name
    at a NUL and turns the separator of the system into ``/``, is bypassed on
    purpose.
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
            info.filename = name
            info.compress_type = compression
            info.create_system = 3
            info.external_attr = (
                mode.get(name, stat.S_IFREG | 0o600) if mode else stat.S_IFREG | 0o600
            ) << 16
            if extra and name in extra:
                info.extra = extra[name]
            archive.writestr(info, content)
    return output.getvalue()


def names_as_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``zipfile`` report the names of the entries as it does on Windows.

    ``ZipFile.infolist`` is wrapped: every ``filename`` becomes the stored name,
    cut at the first NUL and with every ``\\`` turned into ``/``. The stored name
    stays in ``orig_filename``. The simulation depends on ``read_archive`` taking
    the entries from ``infolist()``.
    """
    original = zipfile.ZipFile.infolist

    def infolist(self: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
        infos = original(self)
        for info in infos:
            info.filename = info.orig_filename.split("\x00", 1)[0].replace("\\", "/")
        return infos

    monkeypatch.setattr(zipfile.ZipFile, "infolist", infolist)


def unicode_path_field(name: str, alternative: str) -> bytes:
    """Return a Unicode Path Extra Field (0x7075) that names ``alternative``.

    The field belongs to an entry stored as ``name``: it holds version 1, the
    CRC-32 of the stored name and the alternative name in UTF-8.
    """
    data = struct.pack("<BL", 1, zlib.crc32(name.encode())) + alternative.encode()
    return struct.pack("<HH", 0x7075, len(data)) + data


def flagged(data: bytes, name: str, bits: int, *, local: bool = False) -> bytes:
    """Return ``data`` with ``bits`` or-ed into the flags of the entry ``name``.

    Only the central directory is changed, which is where a reader takes them
    from. With ``local``, the local header of the entry is changed as well,
    which is where a reader that walks the archive from the front, as the
    clock does, takes them from.
    """
    position = _central_entry(data, name)
    old = struct.unpack_from("<H", data, position + 8)[0]
    data = data[: position + 8] + struct.pack("<H", old | bits) + data[position + 10 :]
    if local:
        position = local_header(data, name)
        old = struct.unpack_from("<H", data, position + 6)[0]
        data = (
            data[: position + 6] + struct.pack("<H", old | bits) + data[position + 8 :]
        )
    return data


def local_header(data: bytes, name: str) -> int:
    """Return the position of the local header of the entry ``name``."""
    encoded = name.encode()
    position = 0
    while (position := data.find(_LOCAL, position)) >= 0:
        name_length = struct.unpack_from("<H", data, position + 26)[0]
        if data[position + 30 : position + 30 + name_length] == encoded:
            return position
        position += 4
    raise AssertionError("the entry is not in the archive")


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


GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01"
MP3 = b"\xff\xfb\x90\x00" + bytes(range(200))
SOURCE = '# @config who text "Name"\r\nreturn nil # ü \U0001f600'
ORIGIN = {
    "name": "mail.gif",
    "hub": "https://hub.example.invalid/icons/",
    "slug": "mail",
    "sha256": "a" * 64,
}
# What a full backup holds, by entry. The values are made up.
FULL_FILES: dict[str, bytes] = {
    "settings.json": b'{"brightness":20,"textColor":"#33CC99"}',
    "system.json": (
        b'{"wifiSsid":"net-a","wifiPass":"wifi-pass-1","hostname":"clock-a",'
        b'"authEnabled":true,"authUser":"adm","authPass":"auth-pass-1"}'
    ),
    "apploop.json": b'{"order":["Time","weather"],"disabled":["Date"]}',
    "radio.json": b'{"stations":[{"name":"A","url":"http://a.invalid/s"}]}',
    "icon-origins.json": json.dumps([ORIGIN]).encode(),
    "ICONS/mail.gif": GIF,
    "ICONS/b.gif": GIF + b"x",
    "MELODIES/tune.txt": b"tune:d=4,o=5,b=100:e,c",
    "PALETTES/warm": b"FF0000\n00FF00\n",
    "MP3/ding.mp3": MP3,
    "scripts/clock/source.ax": SOURCE.encode(),
    "scripts/clock/config.json": b'{"who":"Ada","every":30}',
    "scripts/clock/data.json": b'{"best":[1,2],"starts":3}',
    "scripts/clock/sounds/ding.mp3": MP3,
    "scripts/plain/source.ax": b"return nil",
}


def a_full_backup(**changes: Any) -> Backup:
    """Return a backup that holds every kind, with the details of ``a_backup``."""
    return a_backup(FULL_FILES, **changes)
