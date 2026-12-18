"""Tests of the own reader of the backup ZIP files that the clock restores."""

import json
import struct
import warnings
import zipfile
from io import BytesIO

import pytest

from tests.backup_archives import flagged, local_header
from tests.backups import make_backup
from tests.firmware_zip import (
    FirmwareZipError,
    check_firmware_backup,
    is_known_name,
    is_valid_link,
    read_local_entries,
)

_GIF = b"GIF89a" + bytes(range(40))
_MP3 = b"\xff\xfb\x90\x00" + bytes(range(200))
_LINK = {
    "name": "mail.gif",
    "hub": "https://hub.example.invalid/icons/",
    "slug": "mail",
    "sha256": "a" * 64,
}
_ENTRIES: list[tuple[str, bytes | str]] = [
    ("config/settings.json", '{"brightness":20}'),
    ("ICONS/mail.gif", _GIF),
    ("MP3/ding.mp3", _MP3),
]


def _reason(data: bytes) -> str:
    with pytest.raises(FirmwareZipError) as caught:
        check_firmware_backup(data)
    return caught.value.reason


def _with_crc(data: bytes, name: str, crc: int) -> bytes:
    position = local_header(data, name) + 14
    return data[:position] + struct.pack("<I", crc) + data[position + 4 :]


def test_a_stored_backup_is_read_in_its_order() -> None:
    backup = check_firmware_backup(make_backup(_ENTRIES))

    assert backup.manifest == {"app": "awtrix-ng", "backupFormat": 1}
    assert list(backup.entries) == [name for name, _ in _ENTRIES]
    assert backup.entries["ICONS/mail.gif"] == _GIF
    assert backup.json("config/settings.json") == {"brightness": 20}
    assert backup.crc_mismatches == ()


def test_the_reader_stops_at_the_central_directory() -> None:
    entries = read_local_entries(make_backup(_ENTRIES))

    assert [entry.name for entry in entries] == [
        "manifest.json",
        *(name for name, _ in _ENTRIES),
    ]
    assert all(entry.crc_ok for entry in entries)


def test_an_archive_without_a_central_directory_is_read() -> None:
    data = make_backup(_ENTRIES)
    local_part = data[: data.find(b"PK\x01\x02")]

    assert len(read_local_entries(local_part)) == len(_ENTRIES) + 1


def test_a_compressed_entry_is_refused() -> None:
    data = make_backup(_ENTRIES, compressed=["ICONS/mail.gif"])

    assert _reason(data) == "compressed"


def test_a_compressed_manifest_is_refused() -> None:
    output = BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", '{"app":"awtrix-ng","backupFormat":1}')

    assert _reason(output.getvalue()) == "compressed"


def test_a_data_descriptor_is_refused() -> None:
    data = flagged(make_backup(_ENTRIES), "ICONS/mail.gif", 0x8, local=True)

    assert _reason(data) == "data_descriptor"


def test_a_manifest_that_is_not_first_is_refused() -> None:
    assert _reason(make_backup(_ENTRIES, manifest_first=False)) == "manifest_not_first"


@pytest.mark.parametrize("entries", [[], _ENTRIES])
def test_a_missing_manifest_is_refused(entries: list[tuple[str, bytes | str]]) -> None:
    assert _reason(make_backup(entries, manifest=None)) == "manifest_missing"


def test_a_manifest_over_4_kib_is_refused() -> None:
    manifest = {"app": "awtrix-ng", "backupFormat": 1, "pad": "x" * 4096}

    assert _reason(make_backup(_ENTRIES, manifest=manifest)) == "manifest_too_large"


def test_a_manifest_of_4_kib_is_taken() -> None:
    manifest = {"app": "awtrix-ng", "backupFormat": 1, "pad": ""}
    manifest["pad"] = "x" * (4096 - len(json.dumps(manifest)))

    assert check_firmware_backup(make_backup(manifest=manifest)).entries == {}


@pytest.mark.parametrize(
    ("manifest", "reason"),
    [
        ({"app": "awtrix", "backupFormat": 1}, "wrong_app"),
        ({"backupFormat": 1}, "wrong_app"),
        ({"app": "awtrix-ng", "backupFormat": 2}, "unsupported_format"),
        ({"app": "awtrix-ng", "backupFormat": 0}, "unsupported_format"),
        ({"app": "awtrix-ng", "backupFormat": True}, "unsupported_format"),
        ({"app": "awtrix-ng", "backupFormat": "1"}, "unsupported_format"),
        ({"app": "awtrix-ng"}, "unsupported_format"),
        (["awtrix-ng", 1], "bad_manifest"),
    ],
)
def test_a_manifest_of_another_app_or_format_is_refused(
    manifest: object, reason: str
) -> None:
    assert _reason(make_backup(_ENTRIES, manifest=manifest)) == reason


def test_a_manifest_that_is_no_json_is_refused() -> None:
    data = make_backup([("manifest.json", b"{"), *_ENTRIES], manifest=None)

    assert _reason(data) == "bad_manifest"


def test_an_archive_cut_inside_an_entry_is_refused() -> None:
    data = make_backup(_ENTRIES)

    assert _reason(data[: data.find(b"PK\x01\x02") - 10]) == "truncated"


def test_an_archive_cut_inside_a_header_is_refused() -> None:
    data = make_backup(_ENTRIES)

    assert _reason(data[: local_header(data, "MP3/ding.mp3") + 12]) == "truncated"


def test_data_that_is_no_archive_is_refused() -> None:
    assert _reason(b"not a zip file") == "not_a_zip"


def test_a_crc_mismatch_of_an_entry_is_reported() -> None:
    data = _with_crc(make_backup(_ENTRIES), "ICONS/mail.gif", 0)

    backup = check_firmware_backup(data)

    assert backup.crc_mismatches == ("ICONS/mail.gif",)
    assert list(backup.entries) == [name for name, _ in _ENTRIES]


def test_a_crc_mismatch_of_the_manifest_is_refused() -> None:
    data = _with_crc(make_backup(_ENTRIES), "manifest.json", 0)

    assert _reason(data) == "manifest_crc"


def test_a_name_over_512_bytes_is_refused() -> None:
    data = make_backup([("ICONS/" + "a" * 507 + ".gif", _GIF)])

    assert _reason(data) == "bad_name_length"


def test_an_extra_field_over_4096_bytes_is_refused() -> None:
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("manifest.json", '{"app":"awtrix-ng","backupFormat":1}')
        info = zipfile.ZipInfo("ICONS/mail.gif")
        info.extra = struct.pack("<HH", 0xCAFE, 4093) + bytes(4093)
        archive.writestr(info, _GIF)

    assert _reason(output.getvalue()) == "bad_extra_length"


@pytest.mark.parametrize(
    "name",
    [
        "settings.json",
        "config/other.json",
        "scripts/clock/source.ax",
        "SCRIPTS/clock.txt",
        "SCRIPTS/clock/sounds/ding.mp3",
        "SCRIPTS/clock/ding.wav",
        "ICONS/sub/mail.gif",
        "ICONS/..gif",
        "ICONS/",
        "manifest.json",
    ],
)
def test_a_name_that_the_clock_does_not_know_is_refused(name: str) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        data = make_backup([(name, b"{}")])

    assert _reason(data) in ("unknown_entry", "duplicate_entry")


@pytest.mark.parametrize(
    "name",
    [
        "config/wifi.json",
        "config/system.json",
        "config/settings.json",
        "config/icon-origins.json",
        "apploop.json",
        "radio.json",
        "ICONS/mail.gif",
        "MELODIES/tune.txt",
        "PALETTES/warm",
        "MP3/ding.mp3",
        "SCRIPTS/clock.ax",
        "SCRIPTS/clock.store.json",
        "SCRIPTS/clock/ding.mp3",
    ],
)
def test_the_names_of_the_clock_are_known(name: str) -> None:
    assert is_known_name(name)


def test_a_name_that_comes_twice_is_refused() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        data = make_backup([*_ENTRIES, ("ICONS/mail.gif", _GIF)])

    assert _reason(data) == "duplicate_entry"


@pytest.mark.parametrize(
    ("name", "limit"),
    [
        ("config/settings.json", 64 * 1024),
        ("config/system.json", 64 * 1024),
        ("config/wifi.json", 64 * 1024),
        ("apploop.json", 64 * 1024),
        ("radio.json", 64 * 1024),
        ("config/icon-origins.json", 16 * 1024),
    ],
)
def test_a_json_entry_over_its_limit_is_refused(name: str, limit: int) -> None:
    content = b'{"icons":[]}'

    assert check_firmware_backup(make_backup([(name, content.ljust(limit))])).entries
    assert (
        _reason(make_backup([(name, content.ljust(limit + 1))])) == "metadata_too_large"
    )


def test_a_large_file_has_no_limit() -> None:
    content = bytes(70 * 1024)

    backup = check_firmware_backup(make_backup([("MP3/long.mp3", content)]))

    assert backup.entries["MP3/long.mp3"] == content


def _origins(document: object) -> bytes:
    return make_backup([("config/icon-origins.json", json.dumps(document))])


def test_links_of_icons_that_the_clock_takes_are_read() -> None:
    links = [_LINK, {**_LINK, "name": "b.jpg"}]

    backup = check_firmware_backup(_origins({"icons": links}))

    assert backup.json("config/icon-origins.json") == {"icons": links}


@pytest.mark.parametrize(
    "link",
    [
        _LINK,
        {**_LINK, "name": "Z_-9.jpg"},
        {**_LINK, "name": "a" * 32 + ".gif"},
        {**_LINK, "hub": "https://h.invalid/icons/"},
        {**_LINK, "hub": "https://Hub-1.example.invalid:8443/a/b_c/icons/"},
        {**_LINK, "slug": "a" * 32},
        {**_LINK, "extra": 1},
    ],
)
def test_a_link_by_the_rules_of_the_clock_is_valid(link: dict[str, object]) -> None:
    assert is_valid_link(link)


@pytest.mark.parametrize(
    "link",
    [
        {**_LINK, "name": "mail.png"},
        {**_LINK, "name": "a" * 33 + ".gif"},
        {**_LINK, "name": "ma il.gif"},
        {**_LINK, "hub": "http://hub.example.invalid/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid/icon/"},
        {**_LINK, "hub": "https://h.in/icons/"[:15]},
        {**_LINK, "hub": "https://hub.example.invalid/" + "a" * 206 + "/icons/"},
        {**_LINK, "hub": "https://user@hub.example.invalid/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid/icons/?/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid/a%2F/icons/"},
        {**_LINK, "hub": "https://.hub.example.invalid/icons/"},
        {**_LINK, "hub": "https://hub..example.invalid/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid:0/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid:65536/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid:/icons/"},
        {**_LINK, "hub": "https://hub.example.invalid//icons/"},
        {**_LINK, "hub": "https://hub.example.invalid/../icons/"},
        {**_LINK, "hub": "https://hub.example.invalid/a b/icons/"},
        {**_LINK, "slug": ""},
        {**_LINK, "slug": "Mail"},
        {**_LINK, "slug": "a" * 33},
        {**_LINK, "sha256": "A" * 64},
        {**_LINK, "sha256": "a" * 63},
        {key: value for key, value in _LINK.items() if key != "slug"},
        {**_LINK, "slug": 1},
        ["mail.gif"],
    ],
)
def test_a_link_against_the_rules_of_the_clock_is_refused(link: object) -> None:
    assert not is_valid_link(link)
    assert _reason(_origins({"icons": [_LINK, link]})) == "bad_icon_origins"


@pytest.mark.parametrize(
    "document",
    [
        {"icons": [_LINK, {**_LINK, "slug": "other"}]},
        {"icons": [{**_LINK, "name": f"icon{index}.gif"} for index in range(65)]},
        {"icons": {}},
        [_LINK],
    ],
)
def test_links_that_the_clock_skips_are_refused(document: object) -> None:
    assert _reason(_origins(document)) == "bad_icon_origins"


def test_64_links_are_read() -> None:
    links = [{**_LINK, "name": f"icon{index}.gif"} for index in range(64)]

    assert check_firmware_backup(_origins({"icons": links})).entries
