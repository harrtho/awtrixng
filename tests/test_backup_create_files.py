"""Tests of the files that ``maintenance.create_backup`` reads from a made-up clock."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from awtrixng import Backup
from tests.backup_clock import BackupClock, reply
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve

_MARK = "FILESMARK-2290-pd"
_GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01"
_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
_MP3 = b"\xff\xfb\x90\x00" + bytes(range(256)) * 2
_ORIGIN = {
    "name": "mail.gif",
    "hub": "https://hub.example.invalid/icons/",
    "slug": "mail",
    "sha256": "a" * 64,
}


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the time of the backup the same, so that two backups compare equal."""
    monkeypatch.setattr(
        "awtrixng._backup_collect._now",
        lambda: datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC),
    )


async def _create(clock: Driver, **options: Any) -> Backup:
    return await resolve(clock.client.maintenance.create_backup(**options))


def _clock_with_files() -> BackupClock:
    clock = BackupClock()
    clock.folders = {
        "ICONS": {"mail.gif": _GIF, "a b.jpg": _JPG, "ü.gif": b"GIF89a"},
        "MELODIES": {"tune.txt": b"tune:d=4,o=5,b=100:e,c", "raw": b"raw:d=4:8c"},
        "PALETTES": {"warm": b"FF0000\n00FF00\n"},
        "MP3": {"ding.mp3": _MP3},
    }
    clock.origins = [_ORIGIN]
    return clock


async def test_the_files_of_the_four_folders_are_read_byte_for_byte(
    connect: Connect,
) -> None:
    clock = _clock_with_files()
    backup = await _create(
        connect(clock), kinds=["icons", "melodies", "palettes", "mp3"]
    )

    assert backup._files == {
        "ICONS/mail.gif": _GIF,
        "ICONS/a b.jpg": _JPG,
        "ICONS/ü.gif": b"GIF89a",
        "MELODIES/tune.txt": b"tune:d=4,o=5,b=100:e,c",
        "MELODIES/raw": b"raw:d=4:8c",
        "PALETTES/warm": b"FF0000\n00FF00\n",
        "MP3/ding.mp3": _MP3,
    }
    assert backup.skipped == ()
    assert backup.warnings == ()
    assert Backup.from_bytes(backup.to_bytes()) == backup


async def test_the_requests_are_reads_in_the_order_of_the_kinds(
    connect: Connect,
) -> None:
    clock = _clock_with_files()
    await _create(connect(clock), kinds=["mp3", "icons", "melodies"])

    assert clock.keys == [
        "GET /api/v1/capabilities",
        "GET /api/v1/version",
        "GET /api/v1/files?dir=/ICONS",
        "GET /ICONS/mail.gif",
        "GET /ICONS/a b.jpg",
        "GET /ICONS/ü.gif",
        "GET /api/v1/files?dir=/MELODIES",
        "GET /MELODIES/tune.txt",
        "GET /MELODIES/raw",
        "GET /api/v1/files?dir=/MP3",
        "GET /MP3/ding.mp3",
    ]
    assert {request.method for request in clock.requests} == {"GET"}
    assert clock.unrouted == []


async def test_a_folder_without_files_gives_no_entry(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["icons", "mp3"])

    assert backup._files == {}
    assert backup.skipped == ()


async def test_the_links_of_the_icons_are_read_as_they_are_stored(
    connect: Connect,
) -> None:
    clock = _clock_with_files()
    stale = {**_ORIGIN, "name": "old.gif", "sha256": "0" * 64}
    clock.origins = [_ORIGIN, stale]
    backup = await _create(connect(clock), kinds=["icon_origins"])

    assert json.loads(backup._files["icon-origins.json"]) == [_ORIGIN, stale]
    assert clock.keys[-1] == "GET /api/v1/icons/origins"


async def test_links_that_lack_a_value_are_left_out(connect: Connect) -> None:
    clock = _clock_with_files()
    clock.origins = [_ORIGIN, {"name": "x.gif", "hub": "https://h.invalid/icons/"}]
    backup = await _create(connect(clock), kinds=["icon_origins"])

    assert json.loads(backup._files["icon-origins.json"]) == [_ORIGIN]


async def test_no_links_give_no_entry(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["icon_origins"])

    assert backup._files == {}


async def test_a_name_that_cannot_be_sent_again_is_counted_and_not_read(
    connect: Connect,
) -> None:
    clock = _clock_with_files()
    clock.folders["ICONS"][f'{_MARK}".gif'] = _GIF
    clock.folders["MP3"][f"{_MARK} x.mp3"] = _MP3
    clock.folders["MP3"]["a" * 40 + ".mp3"] = _MP3
    backup = await _create(connect(clock), kinds=["icons", "mp3"])

    assert [(note.kind, note.code, note.count) for note in backup.warnings] == [
        ("icons", "name_not_portable", 1),
        ("mp3", "name_not_portable", 2),
    ]
    assert not any('"' in key for key in clock.keys)
    assert all(_MARK not in key for key in clock.keys)
    assert _MARK not in repr(backup)
    assert _MARK not in backup.warnings[0].model_dump_json()
    assert set(backup._files) == {
        "ICONS/mail.gif",
        "ICONS/a b.jpg",
        "ICONS/ü.gif",
        "MP3/ding.mp3",
    }


async def test_a_file_that_is_gone_when_it_is_read_is_a_warning(
    connect: Connect,
) -> None:
    clock = _clock_with_files()
    clock.vanished = {"/ICONS/mail.gif", "/ICONS/ü.gif"}
    backup = await _create(connect(clock), kinds=["icons"])

    assert list(backup._files) == ["ICONS/a b.jpg"]
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("icons", "file_vanished", 2)
    ]
    assert backup.skipped == ()


async def test_a_file_above_the_limit_is_counted_and_not_read(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("awtrixng._backup_collect.MAX_ENTRY_BYTES", 30)
    clock = _clock_with_files()
    backup = await _create(connect(clock), kinds=["mp3", "melodies"])

    assert list(backup._files) == ["MELODIES/tune.txt", "MELODIES/raw"]
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("mp3", "too_large", 1)
    ]
    assert "GET /MP3/ding.mp3" not in clock.keys


async def test_files_that_do_not_fit_in_a_backup_are_counted(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("awtrixng._backup_collect.MAX_TOTAL_BYTES", 25)
    clock = _clock_with_files()
    backup = await _create(connect(clock), kinds=["melodies", "palettes"])

    assert list(backup._files) == ["MELODIES/tune.txt"]
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("melodies", "too_large", 1),
        ("palettes", "too_large", 1),
    ]


async def test_too_many_files_are_counted(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("awtrixng._backup_collect.MAX_ENTRIES", 2)
    clock = _clock_with_files()
    backup = await _create(connect(clock), kinds=["icons"])

    assert len(backup._files) == 2
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("icons", "too_large", 1)
    ]


@pytest.mark.parametrize(
    ("status", "code"), [(404, "notFound"), (503, "unavailable"), (409, "conflict")]
)
async def test_a_kind_that_the_clock_cannot_give_is_skipped(
    connect: Connect, status: int, code: str
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        return reply(status, {"error": {"code": code, "message": "no"}})

    clock = _clock_with_files()
    clock.set("GET /api/v1/files?dir=/MP3", refuse)
    backup = await _create(connect(clock), kinds=["mp3", "icons"])

    assert [(n.kind, n.reason) for n in backup.skipped] == [("mp3", "unavailable")]
    assert "ICONS/mail.gif" in backup._files


async def test_another_error_is_raised(connect: Connect) -> None:
    from awtrixng import ApiError

    def fail(request: httpx.Request) -> httpx.Response:
        return reply(500, {"error": {"code": "storageError", "message": "no"}})

    clock = _clock_with_files()
    clock.set("GET /api/v1/files?dir=/ICONS", fail)

    with pytest.raises(ApiError):
        await _create(connect(clock), kinds=["icons"])


async def test_an_error_while_a_file_is_read_is_raised(connect: Connect) -> None:
    from awtrixng import AuthenticationError

    def refuse(request: httpx.Request) -> httpx.Response:
        return reply(401, {"error": {"code": "unauthorized", "message": "no"}})

    clock = _clock_with_files()
    clock.set("GET /ICONS/a b.jpg", refuse)

    with pytest.raises(AuthenticationError):
        await _create(connect(clock), kinds=["icons"])
    assert clock.keys[-1] == "GET /ICONS/a b.jpg"


async def test_both_clients_make_the_same_backup() -> None:
    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        driver = driver_class(_clock_with_files(), "clock.invalid")
        try:
            results.append(
                (
                    await _create(
                        driver,
                        kinds=["icons", "melodies", "palettes", "mp3", "icon_origins"],
                    )
                ).to_bytes()
            )
        finally:
            await driver.close()

    assert results[0] == results[1]


async def test_the_content_of_the_files_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _clock_with_files()
    clock.folders["PALETTES"]["warm"] = f"{_MARK}\n".encode()
    clock.origins = [{**_ORIGIN, "slug": "marked"}]
    with caplog.at_level(logging.DEBUG):
        backup = await _create(
            connect(clock), kinds=["icons", "palettes", "icon_origins"]
        )

    assert _MARK.encode() in backup._files["PALETTES/warm"]
    assert caplog.records
    for record in caplog.records:
        assert _MARK not in repr(record.__dict__)
        assert "marked" not in repr(record.__dict__)
