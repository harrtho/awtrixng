"""Tests of the settings, the order of the apps and the stations that are restored."""

import json
from typing import Any

import pytest

from awtrixng import BackupRestoreError, BackupRestoreResult
from tests.answers import ESP32_CAPABILITIES
from tests.backup_archives import a_backup
from tests.backup_clock import BackupClock, reply, storage
from tests.clients import Connect, Driver, resolve

_MARK = "SETTINGMARK-3380-vp"
_SETTINGS = b'{"brightness":20,"textColor":"#33CC99"}'
_LOOP = b'{"order":["Time","weather"],"disabled":["Date"]}'


def _stations(*names: str) -> list[dict[str, str]]:
    return [{"name": name, "url": f"http://{name}.invalid/s"} for name in names]


def _radio(*names: str) -> bytes:
    return json.dumps({"stations": _stations(*names)}).encode()


async def _restore(clock: Driver, backup: Any, **options: Any) -> BackupRestoreResult:
    options.setdefault("confirm", True)
    return await resolve(clock.client.maintenance.restore_backup(backup, **options))


async def test_the_settings_are_sent_as_one_change(connect: Connect) -> None:
    clock = BackupClock()

    result = await _restore(
        connect(clock), a_backup({"settings.json": _SETTINGS}), kinds=["settings"]
    )

    assert clock.settings_changes == [{"brightness": 20, "textColor": "#33CC99"}]
    assert result.applied == {"settings": 1}


async def test_the_order_of_the_apps_is_set_with_the_complete_disabled_list(
    connect: Connect,
) -> None:
    clock = BackupClock()

    result = await _restore(
        connect(clock), a_backup({"apploop.json": _LOOP}), kinds=["app_order"]
    )

    assert json.loads(clock.apploop or b"") == json.loads(_LOOP)
    assert result.applied == {"app_order": 1}


async def test_the_stations_of_the_clock_stay_and_those_of_the_backup_follow(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.stations = _stations("own", "same")
    clock.stations[1]["url"] = "http://old.invalid/s"

    result = await _restore(
        connect(clock),
        a_backup({"radio.json": _radio("same", "new")}),
        kinds=["radio_stations"],
    )

    assert [s["name"] for s in clock.stations] == ["own", "same", "new"]
    assert clock.stations[1]["url"] == "http://same.invalid/s"
    assert result.applied == {"radio_stations": 2}
    assert result.warnings == ()


async def test_stations_that_do_not_fit_are_left_out_and_none_of_the_clock_is(
    connect: Connect,
) -> None:
    clock = BackupClock()
    own = [f"own{i}" for i in range(31)]
    clock.stations = _stations(*own)

    result = await _restore(
        connect(clock),
        a_backup({"radio.json": _radio("a", "b", "c")}),
        kinds=["radio_stations"],
    )

    assert [s["name"] for s in clock.stations] == [*own, "a"]
    assert result.applied == {"radio_stations": 1}
    assert [(w.code, w.count) for w in result.warnings] == [("stations_over_limit", 2)]


async def test_a_full_clock_keeps_every_station_and_takes_only_the_changed_ones(
    connect: Connect,
) -> None:
    clock = BackupClock()
    own = [f"own{i}" for i in range(32)]
    clock.stations = _stations(*own)

    result = await _restore(
        connect(clock),
        a_backup({"radio.json": _radio("own3", "extra")}),
        kinds=["radio_stations"],
    )

    assert [s["name"] for s in clock.stations] == own
    assert result.applied == {"radio_stations": 1}
    assert [(w.code, w.count) for w in result.warnings] == [("stations_over_limit", 1)]


async def test_a_station_of_the_clock_that_cannot_be_sent_again_is_counted(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.stations = [
        *_stations("own"),
        {"name": "bad\x01name", "url": "http://x.invalid/s"},
    ]

    result = await _restore(
        connect(clock),
        a_backup({"radio.json": _radio("new")}),
        kinds=["radio_stations"],
    )

    assert [s["name"] for s in clock.stations] == ["own", "new"]
    assert [(w.code, w.count) for w in result.warnings] == [("name_not_portable", 1)]
    assert result.failures == ()


async def test_a_clock_without_a_radio_skips_the_stations(connect: Connect) -> None:
    clock = BackupClock({"GET /api/v1/capabilities": reply(200, ESP32_CAPABILITIES)})

    result = await _restore(
        connect(clock), a_backup({"radio.json": _radio("a")}), kinds=["radio_stations"]
    )

    assert [(s.kind, s.reason) for s in result.skipped] == [
        ("radio_stations", "unsupported")
    ]
    assert result.applied == {}
    assert not [k for k in clock.keys if not k.startswith("GET ")]


async def test_a_refused_change_of_the_settings_is_recorded(connect: Connect) -> None:
    clock = BackupClock()
    clock.set(
        "PATCH /api/v1/settings",
        lambda r: reply(
            422, {"error": {"code": "invalidValue", "message": _MARK, "field": "x"}}
        ),
    )
    files = {"settings.json": _SETTINGS, "apploop.json": _LOOP}

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(files), kinds=["settings", "app_order"])

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("settings", "rejected", 422)
    ]
    assert result.applied == {"app_order": 1}
    assert _MARK not in repr(caught.value) + str(caught.value) + repr(result)


async def test_settings_order_and_stations_come_after_the_files(
    connect: Connect,
) -> None:
    clock = BackupClock()
    files = {
        "settings.json": _SETTINGS,
        "apploop.json": _LOOP,
        "radio.json": _radio("a"),
        "ICONS/a.gif": b"GIF89a",
        "scripts/s/source.ax": b"return nil",
    }

    await _restore(connect(clock), a_backup(files))

    writes = [k.split("?")[0] for k in clock.keys if not k.startswith("GET ")]
    assert writes == [
        "POST /api/v1/files",
        "PUT /api/v1/apps/script/s",
        "PATCH /api/v1/settings",
        "PUT /api/v1/apps/order",
        "PUT /api/v1/audio/stations",
    ]


def _loop(order: list[str], disabled: list[str]) -> bytes:
    return json.dumps({"order": order, "disabled": disabled}).encode()


async def test_an_app_that_is_switched_off_on_the_clock_stays_off(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.apploop = _loop(["Time"], ["Weather", "Date"])

    result = await _restore(
        connect(clock),
        a_backup({"apploop.json": _loop(["Date", "Time"], ["Date", "Moon"])}),
        kinds=["app_order"],
    )

    assert json.loads(clock.apploop or b"") == {
        "disabled": ["Weather", "Date", "Moon"],
        "order": ["Date", "Time"],
    }
    assert result.applied == {"app_order": 1}


async def test_a_clock_without_a_file_of_the_order_has_nothing_switched_off(
    connect: Connect,
) -> None:
    clock = BackupClock()

    await _restore(
        connect(clock),
        a_backup({"apploop.json": _loop(["Time"], ["Date"])}),
        kinds=["app_order"],
    )

    assert json.loads(clock.apploop or b"")["disabled"] == ["Date"]


async def test_an_order_is_not_sent_if_the_apps_that_are_off_cannot_be_read(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.apploop = b"not json"

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock),
            a_backup({"apploop.json": _loop(["Time"], ["Date"])}),
            kinds=["app_order"],
        )

    assert [(f.kind, f.reason) for f in caught.value.result.failures] == [
        ("app_order", "invalid_response")
    ]
    assert clock.apploop == b"not json"


async def test_an_order_that_is_applied_but_not_saved_counts_as_applied(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("PUT /api/v1/apps/order", storage("applied, not saved yet"))

    result = await _restore(
        connect(clock), a_backup({"apploop.json": _LOOP}), kinds=["app_order"]
    )

    assert result.applied == {"app_order": 1}
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("app_order", "not_persisted", 1)
    ]
    assert result.failures == ()


async def test_stations_that_are_applied_but_not_saved_count_as_applied(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.stations = _stations("own", "same")
    clock.set("PUT /api/v1/audio/stations", storage("applied, not saved yet"))

    result = await _restore(
        connect(clock),
        a_backup({"radio.json": _radio("same", "new")}),
        kinds=["radio_stations"],
    )

    assert result.applied == {"radio_stations": 2}
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("radio_stations", "not_persisted", 1)
    ]
    assert result.failures == ()


async def test_an_unsaved_order_and_refused_settings_are_both_in_the_result(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set(
        "PATCH /api/v1/settings",
        lambda r: reply(
            422, {"error": {"code": "invalidValue", "message": _MARK, "field": "x"}}
        ),
    )
    clock.set("PUT /api/v1/apps/order", storage("applied, not saved yet"))
    files = {"settings.json": _SETTINGS, "apploop.json": _LOOP}

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(files), kinds=["settings", "app_order"])

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("settings", "rejected", 422)
    ]
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("app_order", "not_persisted", 1)
    ]
    assert result.applied == {"app_order": 1}


async def test_stations_that_a_full_storage_refuses_are_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("PUT /api/v1/audio/stations", storage("storage full"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock),
            a_backup({"radio.json": _radio("new")}),
            kinds=["radio_stations"],
        )

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("radio_stations", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()


async def test_an_order_that_a_full_storage_refuses_is_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("PUT /api/v1/apps/order", storage("storage full"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock), a_backup({"apploop.json": _LOOP}), kinds=["app_order"]
        )

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("app_order", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()


async def test_an_unsaved_answer_to_the_read_of_the_order_is_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("GET /apploop.json", storage("applied, not saved yet"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock), a_backup({"apploop.json": _LOOP}), kinds=["app_order"]
        )

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("app_order", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()
    assert "PUT /api/v1/apps/order" not in clock.keys


async def test_an_unsaved_answer_to_the_read_of_the_stations_is_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("GET /api/v1/audio/stations", storage("applied, not saved yet"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock),
            a_backup({"radio.json": _radio("new")}),
            kinds=["radio_stations"],
        )

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("radio_stations", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()
    assert "PUT /api/v1/audio/stations" not in clock.keys
