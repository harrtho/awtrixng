"""Tests of the mapping of the settings, the order, the stations and the files."""

import json
from collections.abc import Collection, Mapping

import pytest

from awtrixng import _backup_firmware as firmware
from awtrixng._backup_firmware import FirmwareMapping, map_entries
from awtrixng._backup_restore import prepare
from awtrixng.models.backup import BACKUP_KINDS, BackupKind, BackupWarning
from tests.backup_archives import FULL_FILES, GIF, MP3, a_backup
from tests.firmware_zip import check_firmware_backup

_ALL = frozenset(BACKUP_KINDS) - {"system", "icon_origins", "scripts"}
_MARK = "MAPMARK-7731-pe"


def _map(files: Mapping[str, bytes], wanted: Collection[str] = _ALL) -> FirmwareMapping:
    return map_entries(prepare(a_backup(files), wanted), wanted)


def _entries(mapping: FirmwareMapping) -> dict[str, bytes]:
    return dict(mapping.entries)


def test_the_settings_are_the_body_of_a_change_of_the_settings() -> None:
    mapping = _map({"settings.json": FULL_FILES["settings.json"]})

    assert mapping.entries == [
        ("config/settings.json", b'{"brightness":20,"textColor":"#33CC99"}')
    ]
    assert mapping.categories == ["settings"]
    assert mapping.warnings == []


def test_the_order_of_the_apps_is_the_body_of_a_change_of_the_order() -> None:
    mapping = _map({"apploop.json": FULL_FILES["apploop.json"]})

    (name, content), *_ = mapping.entries
    assert name == "apploop.json"
    assert json.loads(content) == {"disabled": ["Date"], "order": ["Time", "weather"]}
    assert mapping.categories == ["apporder"]


def test_the_stations_are_the_list_that_replaces_those_of_the_clock() -> None:
    mapping = _map({"radio.json": FULL_FILES["radio.json"]})

    assert mapping.entries == [
        ("radio.json", b'{"stations":[{"name":"A","url":"http://a.invalid/s"}]}')
    ]
    assert mapping.categories == ["radio"]


def test_the_files_keep_their_folders_names_and_bytes() -> None:
    files = {
        "MP3/ding.mp3": MP3,
        "ICONS/mail.gif": GIF,
        "PALETTES/warm": b"FF0000\n",
        "ICONS/b.gif": GIF + b"x",
        "MELODIES/tune.txt": b"tune:d=4,o=5,b=100:e,c",
    }

    mapping = _map(files)

    assert mapping.entries == [
        ("ICONS/mail.gif", GIF),
        ("ICONS/b.gif", GIF + b"x"),
        ("MELODIES/tune.txt", b"tune:d=4,o=5,b=100:e,c"),
        ("PALETTES/warm", b"FF0000\n"),
        ("MP3/ding.mp3", MP3),
    ]
    assert mapping.categories == ["icons", "melodies", "palettes", "mp3"]


def test_the_entries_and_the_categories_follow_the_order_of_the_web_ui() -> None:
    mapping = _map(FULL_FILES)

    assert [name for name, _ in mapping.entries] == [
        "apploop.json",
        "config/settings.json",
        "ICONS/mail.gif",
        "ICONS/b.gif",
        "MELODIES/tune.txt",
        "PALETTES/warm",
        "MP3/ding.mp3",
        "radio.json",
    ]
    assert mapping.categories == [
        "settings",
        "icons",
        "melodies",
        "palettes",
        "mp3",
        "radio",
        "apporder",
    ]


def test_only_the_kinds_that_are_wanted_are_mapped() -> None:
    mapping = _map(FULL_FILES, {"icons", "radio_stations"})

    assert [name for name, _ in mapping.entries] == [
        "ICONS/mail.gif",
        "ICONS/b.gif",
        "radio.json",
    ]
    assert mapping.categories == ["icons", "radio"]


def test_a_kind_that_is_wanted_but_not_prepared_is_not_mapped() -> None:
    prepared = prepare(a_backup(FULL_FILES), {"icons"})

    mapping = map_entries(prepared, _ALL)

    assert mapping.categories == ["icons"]


def test_an_empty_backup_maps_to_nothing() -> None:
    mapping = _map({})

    assert mapping == FirmwareMapping()


def test_an_order_over_64_kib_is_left_out_with_a_warning() -> None:
    names = ",".join(f'"app{index:028d}"' for index in range(2100))
    files = {
        "apploop.json": f'{{"order":[{names}],"disabled":[]}}'.encode(),
        "ICONS/mail.gif": GIF,
    }

    mapping = _map(files)

    assert [name for name, _ in mapping.entries] == ["ICONS/mail.gif"]
    assert mapping.categories == ["icons"]
    assert mapping.warnings == [
        BackupWarning(kind="app_order", code="too_large", count=1)
    ]


@pytest.mark.parametrize(
    ("entry", "name", "kind"),
    [
        ("settings.json", "config/settings.json", "settings"),
        ("apploop.json", "apploop.json", "app_order"),
        ("radio.json", "radio.json", "radio_stations"),
    ],
)
def test_a_json_entry_is_kept_up_to_the_limit_and_left_out_above_it(
    monkeypatch: pytest.MonkeyPatch, entry: str, name: str, kind: BackupKind
) -> None:
    files = {entry: FULL_FILES[entry]}
    size = len(_entries(_map(files))[name])

    monkeypatch.setattr(firmware, "MAX_METADATA_BYTES", size)
    assert name in _entries(_map(files))

    monkeypatch.setattr(firmware, "MAX_METADATA_BYTES", size - 1)
    mapping = _map(files)
    assert mapping.entries == []
    assert mapping.categories == []
    assert mapping.warnings == [BackupWarning(kind=kind, code="too_large", count=1)]


def test_the_mapped_entries_make_an_archive_that_the_clock_reads() -> None:
    mapping = _map(FULL_FILES)
    manifest = firmware.firmware_manifest(a_backup().created_at, mapping.categories)

    backup = check_firmware_backup(
        firmware.write_stored_archive(manifest, mapping.entries)
    )

    assert list(backup.entries.items()) == mapping.entries
    assert backup.manifest["categories"] == mapping.categories


def test_the_repr_of_a_mapping_shows_no_entry() -> None:
    mapping = _map({f"ICONS/{_MARK}.gif": _MARK.encode()})

    assert _MARK not in repr(mapping)
    assert "icons" in repr(mapping)
