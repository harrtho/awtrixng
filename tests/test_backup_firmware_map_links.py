"""Tests of the mapping of the links of the icons to the layout of the clock."""

import json
from collections.abc import Collection

import pytest

from awtrixng import _backup_firmware as firmware
from awtrixng._backup_firmware import FirmwareMapping, map_entries
from awtrixng._backup_restore import prepare
from awtrixng.models.backup import BACKUP_KINDS, BackupWarning
from tests.backup_archives import FULL_FILES, GIF, ORIGIN, a_backup
from tests.firmware_zip import check_firmware_backup

_ALL = frozenset(BACKUP_KINDS) - {"system", "scripts"}


def _link(name: str, hub: str = ORIGIN["hub"]) -> dict[str, str]:
    return {**ORIGIN, "name": name, "hub": hub}


def _map(
    links: list[dict[str, str]],
    *,
    icons: bool = True,
    wanted: Collection[str] = _ALL,
) -> FirmwareMapping:
    files = {"icon-origins.json": json.dumps(links).encode()}
    if icons:
        files["ICONS/mail.gif"] = GIF
    return map_entries(prepare(a_backup(files), wanted), wanted)


def test_the_links_are_wrapped_in_the_object_of_the_clock() -> None:
    mapping = _map([ORIGIN])

    assert mapping.entries == [
        ("ICONS/mail.gif", GIF),
        (
            "config/icon-origins.json",
            json.dumps({"icons": [ORIGIN]}, separators=(",", ":")).encode(),
        ),
    ]
    assert json.loads(dict(mapping.entries)["config/icon-origins.json"]) == {
        "icons": [ORIGIN]
    }
    assert mapping.categories == ["icons"]
    assert mapping.warnings == []


def test_the_links_come_after_the_icons_and_before_the_melodies() -> None:
    mapping = map_entries(prepare(a_backup(FULL_FILES), _ALL), _ALL)

    names = [name for name, _ in mapping.entries]
    assert names.index("config/icon-origins.json") == names.index("ICONS/b.gif") + 1
    assert names[names.index("config/icon-origins.json") + 1] == "MELODIES/tune.txt"


def test_a_link_to_an_icon_that_is_not_in_the_backup_is_kept() -> None:
    mapping = _map([_link("absent.jpg")], icons=False)

    assert [name for name, _ in mapping.entries] == ["config/icon-origins.json"]
    assert mapping.categories == ["icons"]


def test_the_links_are_left_out_if_they_are_not_wanted() -> None:
    mapping = _map([ORIGIN], wanted=_ALL - {"icon_origins"})

    assert [name for name, _ in mapping.entries] == ["ICONS/mail.gif"]


def test_64_links_are_kept_and_65_are_left_out() -> None:
    links = [_link(f"icon{index}.gif") for index in range(65)]

    kept = _map(links[:64])
    left_out = _map(links)

    assert "config/icon-origins.json" in dict(kept.entries)
    assert [name for name, _ in left_out.entries] == ["ICONS/mail.gif"]
    assert left_out.warnings == [
        BackupWarning(kind="icon_origins", code="too_large", count=65)
    ]


def test_links_over_16_kib_are_left_out() -> None:
    hub = "https://hub.example.invalid/" + "h" * 200 + "/icons/"
    links = [_link(f"icon{index}.gif", hub) for index in range(60)]

    mapping = _map(links)

    assert len(json.dumps({"icons": links})) > 16 * 1024
    assert [name for name, _ in mapping.entries] == ["ICONS/mail.gif"]
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="too_large", count=60)
    ]


def _origins(mapping: FirmwareMapping) -> object:
    return json.loads(dict(mapping.entries)["config/icon-origins.json"])


@pytest.mark.parametrize(
    "name",
    [
        "mail.png",
        "mail.GIF",
        ".gif",
        "ma il.gif",
        "mail.gif.gif",
        "a" * 33 + ".gif",
    ],
)
def test_a_link_with_a_name_that_the_clock_cannot_link_is_left_out(name: str) -> None:
    mapping = _map([ORIGIN, _link(name)])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.categories == ["icons"]
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="name_not_portable", count=1)
    ]


@pytest.mark.parametrize("name", ["a.gif", "Z_-9.jpg", "a" * 32 + ".jpg"])
def test_the_names_that_the_clock_links_are_kept(name: str) -> None:
    mapping = _map([_link(name)])

    assert _origins(mapping) == {"icons": [_link(name)]}
    assert mapping.warnings == []


@pytest.mark.parametrize(
    "hub",
    [
        "https://h.invalid/icons/",
        "https://Hub-1.example.invalid:8443/a/b_c.d/icons/",
        "https://hub.example.invalid:1/icons/",
        "https://hub.example.invalid:65535/icons/",
        "https://hub.example.invalid/" + "a" * 205 + "/icons/",
    ],
)
def test_the_hubs_that_the_clock_takes_are_kept(hub: str) -> None:
    mapping = _map([_link("mail.gif", hub)])

    assert _origins(mapping) == {"icons": [_link("mail.gif", hub)]}
    assert mapping.warnings == []


@pytest.mark.parametrize(
    "hub",
    [
        "http://hub.example.invalid/icons/",
        "https://hub.example.invalid/icon/",
        "https://h.in/icons/"[:15],
        "https://hub.example.invalid/" + "a" * 206 + "/icons/",
        "https://hub.example.invalid/ä/icons/",
        "https://hub.example.invalid/a b/icons/",
        "https://user@hub.example.invalid/icons/",
        "https://hub.example.invalid/icons/?/icons/",
        "https://hub.example.invalid/icons/#/icons/",
        "https://hub.example.invalid/a%2F/icons/",
        "https://hub.example.invalid/a\\b/icons/",
        "https:///icons/icons/",
        "https://.hub.example.invalid/icons/",
        "https://hub.example.invalid./icons/",
        "https://-hub.example.invalid/icons/",
        "https://hub-.example.invalid-/icons/",
        "https://hub..example.invalid/icons/",
        "https://hub_1.example.invalid/icons/",
        "https://hub.example.invalid:/icons/",
        "https://hub.example.invalid:0/icons/",
        "https://hub.example.invalid:65536/icons/",
        "https://hub.example.invalid:123456/icons/",
        "https://hub.example.invalid:8a/icons/",
        "https://hub.example.invalid:1:2/icons/",
        "https://hub.example.invalid//icons/",
        "https://hub.example.invalid/../icons/",
        "https://hub.example.invalid/./icons/",
        "https://hub.example.invalid/a~b/icons/",
    ],
)
def test_a_link_with_a_hub_that_the_clock_refuses_is_left_out(hub: str) -> None:
    mapping = _map([ORIGIN, _link("b.gif", hub)])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="invalid_link", count=1)
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("slug", ""),
        ("slug", "Mail"),
        ("slug", "a" * 33),
        ("slug", "ma.il"),
        ("sha256", "A" * 64),
        ("sha256", "a" * 63),
        ("sha256", "a" * 65),
        ("sha256", "g" * 64),
    ],
)
def test_a_link_with_a_slug_or_checksum_that_the_clock_refuses_is_left_out(
    key: str, value: str
) -> None:
    mapping = _map([ORIGIN, {**_link("b.gif"), key: value}])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="invalid_link", count=1)
    ]


def test_a_later_link_of_the_same_icon_is_left_out() -> None:
    mapping = _map([ORIGIN, _link(ORIGIN["name"], ORIGIN["hub"] + "x/icons/")])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="name_not_portable", count=1)
    ]


def test_a_link_of_an_icon_whose_earlier_link_was_left_out_is_kept() -> None:
    later = _link("mail.gif", "https://other.example.invalid/icons/")

    mapping = _map([_link("mail.gif", "http://hub.example.invalid/icons/"), later])

    assert _origins(mapping) == {"icons": [later]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="invalid_link", count=1)
    ]


def test_the_links_that_are_left_out_are_counted_by_their_code() -> None:
    links = [
        _link("bad.png"),
        ORIGIN,
        {**_link("b.gif"), "slug": "B"},
        _link(ORIGIN["name"]),
        _link("c.gif"),
        {**_link("d.gif"), "sha256": "x"},
        _link("e.gif", "http://hub.example.invalid/icons/"),
    ]

    mapping = _map(links)

    assert _origins(mapping) == {"icons": [ORIGIN, _link("c.gif")]}
    assert set(mapping.warnings) == {
        BackupWarning(kind="icon_origins", code="name_not_portable", count=2),
        BackupWarning(kind="icon_origins", code="invalid_link", count=3),
    }
    assert len(mapping.warnings) == 2


def test_a_link_with_a_bad_name_and_a_bad_hub_counts_as_its_name() -> None:
    mapping = _map([ORIGIN, _link("bad.png", "http://hub.example.invalid/icons/")])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="name_not_portable", count=1)
    ]


def test_a_later_link_of_a_kept_icon_with_a_bad_hub_counts_as_its_name() -> None:
    later = _link(ORIGIN["name"], "http://hub.example.invalid/icons/")

    mapping = _map([ORIGIN, later])

    assert _origins(mapping) == {"icons": [ORIGIN]}
    assert mapping.warnings == [
        BackupWarning(kind="icon_origins", code="name_not_portable", count=1)
    ]


def test_without_a_valid_link_there_is_no_file_of_the_links() -> None:
    mapping = _map([_link("bad.png"), {**ORIGIN, "sha256": "x"}])

    assert [name for name, _ in mapping.entries] == ["ICONS/mail.gif"]
    assert set(mapping.warnings) == {
        BackupWarning(kind="icon_origins", code="name_not_portable", count=1),
        BackupWarning(kind="icon_origins", code="invalid_link", count=1),
    }


def test_the_limit_of_64_links_counts_the_links_that_are_kept() -> None:
    links = [_link(f"icon{index}.gif") for index in range(64)]
    bad = [_link(f"bad{index}.png") for index in range(3)]
    invalid = [{**_link(f"x{index}.gif"), "slug": "X"} for index in range(3)]

    mapping = _map([*links, *bad, *invalid])

    assert _origins(mapping) == {"icons": links}
    assert set(mapping.warnings) == {
        BackupWarning(kind="icon_origins", code="name_not_portable", count=3),
        BackupWarning(kind="icon_origins", code="invalid_link", count=3),
    }


def test_links_that_are_left_out_and_a_file_over_the_limit_give_both_codes() -> None:
    links = [_link(f"icon{index}.gif") for index in range(65)]

    mapping = _map([*links, {**_link("x.gif"), "sha256": "x"}])

    assert [name for name, _ in mapping.entries] == ["ICONS/mail.gif"]
    assert set(mapping.warnings) == {
        BackupWarning(kind="icon_origins", code="invalid_link", count=1),
        BackupWarning(kind="icon_origins", code="too_large", count=65),
    }


def test_the_links_make_an_entry_that_the_clock_reads() -> None:
    mapping = _map([ORIGIN])
    manifest = firmware.firmware_manifest(a_backup().created_at, mapping.categories)

    backup = check_firmware_backup(
        firmware.write_stored_archive(manifest, mapping.entries)
    )

    assert backup.json("config/icon-origins.json") == {"icons": [ORIGIN]}


def test_the_links_that_are_kept_make_an_entry_that_the_clock_reads() -> None:
    links = [
        ORIGIN,
        _link("b.gif", "https://user@hub.example.invalid/icons/"),
        {**_link("c.gif"), "sha256": "A" * 64},
        _link(ORIGIN["name"], "https://other.example.invalid/icons/"),
        _link("d.jpg", "https://hub.example.invalid:8443/x/icons/"),
    ]
    mapping = _map(links)
    manifest = firmware.firmware_manifest(a_backup().created_at, mapping.categories)

    backup = check_firmware_backup(
        firmware.write_stored_archive(manifest, mapping.entries)
    )

    assert backup.json("config/icon-origins.json") == {"icons": [links[0], links[4]]}
