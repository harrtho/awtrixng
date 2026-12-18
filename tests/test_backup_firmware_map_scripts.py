"""Tests of the mapping of the scripts with their store and sounds."""

import json
from collections.abc import Collection, Mapping

from awtrixng import _backup_firmware as firmware
from awtrixng._backup_firmware import FirmwareMapping, map_entries
from awtrixng._backup_restore import prepare
from awtrixng.models.backup import BACKUP_KINDS, BackupWarning
from tests.backup_archives import FULL_FILES, MP3, SOURCE, a_backup
from tests.firmware_zip import check_firmware_backup

_ALL = frozenset(BACKUP_KINDS)


def _map(files: Mapping[str, bytes], wanted: Collection[str] = _ALL) -> FirmwareMapping:
    return map_entries(prepare(a_backup(files), wanted), wanted)


def _scripts() -> dict[str, bytes]:
    return {
        name: data for name, data in FULL_FILES.items() if name.startswith("scripts/")
    }


def test_a_script_maps_to_its_source_its_store_and_its_sounds() -> None:
    mapping = _map(_scripts())

    assert [name for name, _ in mapping.entries] == [
        "SCRIPTS/clock.ax",
        "SCRIPTS/clock.store.json",
        "SCRIPTS/plain.ax",
        "SCRIPTS/clock/ding.mp3",
    ]
    entries = dict(mapping.entries)
    assert entries["SCRIPTS/clock.ax"] == SOURCE.encode()
    assert json.loads(entries["SCRIPTS/clock.store.json"]) == {
        "who": "Ada",
        "every": 30,
        "best": [1, 2],
        "starts": 3,
    }
    assert entries["SCRIPTS/clock/ding.mp3"] == MP3
    assert mapping.categories == ["scripts"]
    assert mapping.warnings == []


def test_the_source_is_kept_byte_for_byte() -> None:
    mapping = _map({"scripts/clock/source.ax": SOURCE.encode()})

    assert mapping.entries == [("SCRIPTS/clock.ax", SOURCE.encode())]


def test_the_store_holds_the_settings_alone() -> None:
    mapping = _map(
        {
            "scripts/clock/source.ax": b"return nil",
            "scripts/clock/config.json": b'{"who":"Ada"}',
        }
    )

    assert dict(mapping.entries)["SCRIPTS/clock.store.json"] == b'{"who":"Ada"}'


def test_the_store_holds_the_data_alone() -> None:
    mapping = _map(
        {
            "scripts/clock/source.ax": b"return nil",
            "scripts/clock/data.json": b'{"starts":3}',
        }
    )

    assert dict(mapping.entries)["SCRIPTS/clock.store.json"] == b'{"starts":3}'


def test_a_key_of_both_is_taken_from_the_settings_with_a_warning() -> None:
    mapping = _map(
        {
            "scripts/clock/source.ax": b"return nil",
            "scripts/clock/config.json": b'{"who":"Ada","every":30}',
            "scripts/clock/data.json": b'{"who":"Bob","every":5,"starts":3}',
        }
    )

    assert json.loads(dict(mapping.entries)["SCRIPTS/clock.store.json"]) == {
        "who": "Ada",
        "every": 30,
        "starts": 3,
    }
    assert mapping.warnings == [
        BackupWarning(kind="scripts", code="store_key_conflict", count=1)
    ]


def test_a_conflict_is_counted_once_for_every_script() -> None:
    mapping = _map(
        {
            "scripts/a/source.ax": b"return nil",
            "scripts/a/config.json": b'{"who":"Ada","every":30}',
            "scripts/a/data.json": b'{"who":"Bob","every":5}',
            "scripts/b/source.ax": b"return nil",
            "scripts/b/config.json": b'{"who":"Ada"}',
            "scripts/b/data.json": b'{"who":"Bob"}',
            "scripts/c/source.ax": b"return nil",
            "scripts/c/config.json": b'{"who":"Ada"}',
            "scripts/c/data.json": b'{"starts":3}',
        }
    )

    assert mapping.warnings == [
        BackupWarning(kind="scripts", code="store_key_conflict", count=2)
    ]


def test_a_script_without_a_source_is_left_out_with_all_its_parts() -> None:
    mapping = _map(
        {
            "scripts/plain/source.ax": b"return nil",
            "scripts/lost/config.json": b'{"who":"Ada"}',
            "scripts/lost/data.json": b'{"starts":3}',
            "scripts/lost/sounds/ding.mp3": MP3,
        }
    )

    assert mapping.entries == [("SCRIPTS/plain.ax", b"return nil")]
    assert mapping.warnings == [
        BackupWarning(kind="scripts", code="script_without_source", count=1)
    ]


def test_the_sounds_follow_all_scripts() -> None:
    mapping = _map(
        {
            "scripts/a/source.ax": b"return 1",
            "scripts/a/sounds/one.mp3": MP3,
            "scripts/b/source.ax": b"return 2",
            "scripts/b/sounds/two.mp3": MP3 + b"2",
        }
    )

    assert [name for name, _ in mapping.entries] == [
        "SCRIPTS/a.ax",
        "SCRIPTS/b.ax",
        "SCRIPTS/a/one.mp3",
        "SCRIPTS/b/two.mp3",
    ]


def test_the_scripts_are_left_out_if_they_are_not_wanted() -> None:
    assert _map(_scripts(), _ALL - {"scripts"}) == FirmwareMapping()


def test_a_full_backup_follows_the_order_of_the_web_ui() -> None:
    mapping = _map(FULL_FILES)

    assert [name for name, _ in mapping.entries] == [
        "apploop.json",
        "config/wifi.json",
        "config/system.json",
        "config/settings.json",
        "ICONS/mail.gif",
        "ICONS/b.gif",
        "config/icon-origins.json",
        "MELODIES/tune.txt",
        "PALETTES/warm",
        "MP3/ding.mp3",
        "radio.json",
        "SCRIPTS/clock.ax",
        "SCRIPTS/clock.store.json",
        "SCRIPTS/plain.ax",
        "SCRIPTS/clock/ding.mp3",
    ]
    assert mapping.categories == list(firmware.CATEGORIES)


def test_the_scripts_make_entries_that_the_clock_reads() -> None:
    mapping = _map(FULL_FILES)
    manifest = firmware.firmware_manifest(a_backup().created_at, mapping.categories)

    backup = check_firmware_backup(
        firmware.write_stored_archive(manifest, mapping.entries)
    )

    assert list(backup.entries.items()) == mapping.entries
