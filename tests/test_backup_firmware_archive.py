"""Tests of the stored ZIP archive in the layout of the clock, and of its manifest."""

import io
import json
import stat
import zipfile
from datetime import UTC, datetime, timedelta, timezone

import pytest

from awtrixng import _backup_firmware as firmware
from tests.firmware_zip import check_firmware_backup, read_local_entries

_CREATED = datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC)
_MANIFEST = firmware.firmware_manifest(_CREATED, ["settings", "icons"])
_ENTRIES = [
    ("apploop.json", b'{"order":["Time"],"disabled":[]}'),
    ("config/settings.json", b'{"brightness":20}'),
    ("ICONS/mail.gif", b"GIF89a" + bytes(range(40))),
]
_MARK = "ARCHIVEMARK-5120-zt"


def test_the_manifest_names_the_app_the_format_the_time_and_the_categories() -> None:
    assert json.loads(_MANIFEST) == {
        "app": "awtrix-ng",
        "backupFormat": 1,
        "createdAt": "2026-12-17T09:30:15Z",
        "categories": ["settings", "icons"],
    }


def test_the_manifest_names_no_clock() -> None:
    assert b"device" not in _MANIFEST
    assert b"host" not in _MANIFEST


def test_the_time_of_the_manifest_is_in_utc_and_to_the_second() -> None:
    moment = datetime(
        2026, 12, 17, 10, 30, 15, 999999, tzinfo=timezone(timedelta(hours=1))
    )

    manifest = json.loads(firmware.firmware_manifest(moment, []))

    assert manifest["createdAt"] == "2026-12-17T09:30:15Z"
    assert manifest["categories"] == []


def test_a_manifest_over_4096_bytes_is_refused() -> None:
    with pytest.raises(ValueError, match="manifest") as caught:
        firmware.firmware_manifest(_CREATED, [_MARK] * 300)

    assert _MARK not in str(caught.value)


def test_the_archive_is_read_as_the_clock_reads_it() -> None:
    data = firmware.write_stored_archive(_MANIFEST, _ENTRIES)

    backup = check_firmware_backup(data)

    assert backup.manifest == json.loads(_MANIFEST)
    assert list(backup.entries.items()) == _ENTRIES
    assert backup.crc_mismatches == ()


def test_the_manifest_is_the_first_entry() -> None:
    data = firmware.write_stored_archive(_MANIFEST, _ENTRIES)

    entries = read_local_entries(data)

    assert entries[0].name == "manifest.json"
    assert entries[0].data == _MANIFEST


def test_every_entry_is_stored_with_a_fixed_time_and_mode() -> None:
    data = firmware.write_stored_archive(_MANIFEST, _ENTRIES)

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
    assert [info.filename for info in infos] == [
        "manifest.json",
        *(name for name, _ in _ENTRIES),
    ]
    for info in infos:
        assert info.compress_type == zipfile.ZIP_STORED
        assert info.flag_bits & 0x8 == 0
        assert info.extra == b""
        assert info.date_time == (1980, 1, 1, 0, 0, 0)
        assert info.external_attr >> 16 == stat.S_IFREG | 0o600


def test_the_same_entries_give_the_same_bytes() -> None:
    assert firmware.write_stored_archive(
        _MANIFEST, _ENTRIES
    ) == firmware.write_stored_archive(_MANIFEST, list(_ENTRIES))


def test_an_archive_without_entries_holds_the_manifest() -> None:
    data = firmware.write_stored_archive(_MANIFEST, [])

    assert check_firmware_backup(data).entries == {}


def test_a_name_of_512_bytes_and_a_name_outside_ascii_are_taken() -> None:
    long_name = "ICONS/" + "a" * 502 + ".gif"
    entries = [(long_name, b"GIF89a"), ("MELODIES/über.txt", b"x:d=4:c")]

    data = firmware.write_stored_archive(_MANIFEST, entries)

    assert list(check_firmware_backup(data).entries) == [long_name, "MELODIES/über.txt"]


@pytest.mark.parametrize(
    "entries",
    [
        [("", b"x")],
        [("ICONS/" + _MARK + "a" * 500 + ".gif", b"x")],
        [("ICONS/" + _MARK, b"x"), ("ICONS/" + _MARK, b"y")],
        [("manifest.json", b"{}")],
        [("ICONS/" + _MARK + "\x00.gif", b"x")],
        [("ICONS\\" + _MARK + ".gif", b"x")],
        [("ICONS/a.gif", b"x"), ("ICONS/a.gif\x00" + _MARK, b"y")],
    ],
)
def test_a_name_that_cannot_be_written_is_refused(
    entries: list[tuple[str, bytes]],
) -> None:
    with pytest.raises(ValueError, match="entry name") as caught:
        firmware.write_stored_archive(_MANIFEST, entries)

    assert _MARK not in str(caught.value)


def test_the_constants_are_those_of_the_clock() -> None:
    assert firmware.MAX_MANIFEST_BYTES == 4096
    assert firmware.MAX_METADATA_BYTES == 64 * 1024
    assert firmware.MAX_ICON_ORIGINS_BYTES == 16 * 1024
    assert firmware.MAX_ICON_ORIGINS == 64
    assert firmware.CATEGORIES == (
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
