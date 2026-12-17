"""Tests of the order of the apps and the radio stations that create_backup reads."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest

from awtrixng import Backup
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.backup_clock import BackupClock, reply
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve

_MARK = "RADIOMARK-6618-ge"
_LOOP = {"order": ["Time", "weather", "Date"], "disabled": ["Date", "ghost"]}


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the time of the backup the same, so that two backups compare equal."""
    monkeypatch.setattr(
        "awtrixng._backup_collect._now",
        lambda: datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC),
    )


async def _create(clock: Driver, **options: Any) -> Backup:
    return await resolve(clock.client.maintenance.create_backup(**options))


async def test_the_order_and_the_switched_off_apps_are_read(connect: Connect) -> None:
    clock = BackupClock()
    clock.apploop = json.dumps(_LOOP).encode()
    backup = await _create(connect(clock), kinds=["app_order"])

    assert json.loads(backup._files["apploop.json"]) == _LOOP
    assert clock.keys[-1] == "GET /apploop.json"
    assert backup.warnings == ()


async def test_a_clock_without_the_file_has_no_entry(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["app_order"])

    assert backup._files == {}
    assert backup.skipped == ()
    assert backup.warnings == ()


async def test_empty_lists_give_no_entry(connect: Connect) -> None:
    clock = BackupClock()
    clock.apploop = b'{"order":[],"disabled":[]}'
    backup = await _create(connect(clock), kinds=["app_order"])

    assert backup._files == {}


async def test_names_that_cannot_be_sent_again_are_counted(connect: Connect) -> None:
    clock = BackupClock()
    clock.apploop = json.dumps(
        {"order": ["next", "a b", "Time", 5], "disabled": [f"{_MARK} x", "order"]}
    ).encode()
    backup = await _create(connect(clock), kinds=["app_order"])

    assert json.loads(backup._files["apploop.json"]) == {
        "order": ["Time"],
        "disabled": [],
    }
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("app_order", "name_not_portable", 5)
    ]
    assert _MARK not in repr(backup)


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b"[]",
        b"{}",
        b'{"order":[]}',
        b'{"order":{},"disabled":[]}',
        b"null",
    ],
)
async def test_a_file_that_is_not_an_order_is_skipped(
    connect: Connect, content: bytes
) -> None:
    clock = BackupClock()
    clock.apploop = content
    backup = await _create(connect(clock), kinds=["app_order"])

    assert backup._files == {}
    assert [(n.kind, n.reason) for n in backup.skipped] == [("app_order", "unreadable")]


async def test_the_radio_stations_are_read(connect: Connect) -> None:
    clock = BackupClock()
    clock.stations = [
        {"name": "A", "url": "http://a.invalid/stream"},
        {"name": "B", "url": f"https://b.invalid/s?token={_MARK}"},
    ]
    backup = await _create(connect(clock), kinds=["radio_stations"])

    assert json.loads(backup._files["radio.json"]) == {"stations": clock.stations}
    assert clock.keys[-1] == "GET /api/v1/audio/stations"


async def test_no_stations_give_no_entry(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["radio_stations"])

    assert backup._files == {}
    assert backup.skipped == ()


async def test_a_station_with_a_control_character_is_counted(connect: Connect) -> None:
    clock = BackupClock()
    clock.stations = [
        {"name": "A", "url": "http://a.invalid/s"},
        {"name": "B\n", "url": "http://b.invalid/s"},
        {"name": "C"},
    ]
    backup = await _create(connect(clock), kinds=["radio_stations"])

    assert json.loads(backup._files["radio.json"]) == {
        "stations": [{"name": "A", "url": "http://a.invalid/s"}]
    }
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("radio_stations", "name_not_portable", 2)
    ]


@pytest.mark.parametrize("capabilities", [ESP32_CAPABILITIES])
async def test_a_platform_without_stations_is_a_skipped_kind(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    clock = BackupClock({"GET /api/v1/capabilities": reply(200, capabilities)})
    clock.stations = [{"name": "A", "url": "http://a.invalid/s"}]
    backup = await _create(connect(clock), kinds=["radio_stations", "settings"])

    assert backup.platform == "esp32"
    assert [(n.kind, n.reason) for n in backup.skipped] == [
        ("radio_stations", "unsupported")
    ]
    assert "radio.json" not in backup._files
    assert "GET /api/v1/audio/stations" not in clock.keys
    assert "settings.json" in backup._files


async def test_a_tc002_has_stations(connect: Connect) -> None:
    clock = BackupClock({"GET /api/v1/capabilities": reply(200, TC002_CAPABILITIES)})
    clock.stations = [{"name": "A", "url": "http://a.invalid/s"}]
    backup = await _create(connect(clock), kinds=["radio_stations"])

    assert backup.platform == "tc002"
    assert "radio.json" in backup._files


async def test_both_clients_make_the_same_backup() -> None:
    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        clock = BackupClock()
        clock.apploop = json.dumps(_LOOP).encode()
        clock.stations = [{"name": "A", "url": "http://a.invalid/s"}]
        driver = driver_class(clock, "clock.invalid")
        try:
            results.append(
                (
                    await _create(driver, kinds=["app_order", "radio_stations"])
                ).to_bytes()
            )
        finally:
            await driver.close()

    assert results[0] == results[1]


async def test_the_addresses_of_the_stations_are_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = BackupClock()
    clock.stations = [{"name": "A", "url": f"https://a.invalid/s?token={_MARK}"}]
    with caplog.at_level(logging.DEBUG):
        backup = await _create(connect(clock), kinds=["radio_stations"])

    assert _MARK.encode() in backup._files["radio.json"]
    assert caplog.records
    assert all(_MARK not in repr(record.__dict__) for record in caplog.records)
    assert _MARK not in repr(backup)
