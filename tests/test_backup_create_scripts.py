"""Tests of the scripts that ``maintenance.create_backup`` reads from a made-up clock."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest

from awtrixng import ApiError, AuthenticationError, Backup
from tests.backup_clock import BackupClock, Script, reply
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve

_MARK = "SCRIPTMARK-4471-lx"
_MP3 = b"\xff\xfb\x90\x00" + bytes(range(100))
# CRLF, a missing newline at the end, accents and a character outside the BMP.
_SOURCE = '# @config who text "Name"\r\nreturn nil # ü \U0001f600'
_FIELD = {
    "key": "who",
    "type": "text",
    "label": "Name",
    "default": "World",
    "value": "Ada",
}
_NUMBER = {
    "key": "every",
    "type": "number",
    "label": "Refresh",
    "default": 15,
    "value": 30,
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


def _clock() -> BackupClock:
    clock = BackupClock()
    clock.scripts = {
        "clock": Script(
            source=_SOURCE,
            config=[_FIELD, _NUMBER],
            data={"starts": 3, "best": [1, 2, {"x": "y"}]},
            sounds={"ding.mp3": _MP3},
        ),
        "plain": Script(source="return nil"),
    }
    return clock


async def test_a_script_is_read_with_its_source_settings_data_and_sounds(
    connect: Connect,
) -> None:
    clock = _clock()
    backup = await _create(connect(clock), kinds=["scripts"])
    files = backup._files

    assert files["scripts/clock/source.ax"] == _SOURCE.encode()
    assert json.loads(files["scripts/clock/config.json"]) == {"who": "Ada", "every": 30}
    assert json.loads(files["scripts/clock/data.json"]) == {
        "starts": 3,
        "best": [1, 2, {"x": "y"}],
    }
    assert files["scripts/clock/sounds/ding.mp3"] == _MP3
    assert Backup.from_bytes(backup.to_bytes()) == backup


async def test_a_script_without_settings_data_and_sounds_has_a_source_only(
    connect: Connect,
) -> None:
    clock = _clock()
    backup = await _create(connect(clock), kinds=["scripts"])

    assert [name for name in backup._files if name.startswith("scripts/plain/")] == [
        "scripts/plain/source.ax"
    ]


async def test_the_requests_are_reads_in_the_order_of_the_scripts(
    connect: Connect,
) -> None:
    clock = _clock()
    await _create(connect(clock), kinds=["scripts"])

    assert clock.keys == [
        "GET /api/v1/capabilities",
        "GET /api/v1/version",
        "GET /api/v1/apps",
        "GET /api/v1/apps/script/clock",
        "GET /api/v1/apps/clock/config",
        "GET /api/v1/apps/clock/data",
        "GET /api/v1/apps/script/clock/sounds",
        "GET /SCRIPTS/clock/ding.mp3",
        "GET /api/v1/apps/script/plain",
        "GET /api/v1/apps/plain/config",
        "GET /api/v1/apps/plain/data",
        "GET /api/v1/apps/script/plain/sounds",
    ]
    assert clock.unrouted == []


async def test_only_scripts_are_read_and_no_secret_route_is_asked(
    connect: Connect,
) -> None:
    clock = _clock()
    await _create(connect(clock))

    paths = [request.url.path for request in clock.requests]
    assert not any(path.startswith("/api/v1/secrets") for path in paths)
    assert not any(path.startswith("/api/v1/oauth") for path in paths)
    assert not any("secret" in str(request.url.query) for request in clock.requests)


async def test_a_script_with_an_error_is_read_all_the_same_and_counted(
    connect: Connect,
) -> None:
    clock = _clock()
    clock.scripts["broken"] = Script(
        source="this is not berry (((", error={"message": f"{_MARK} line", "line": 1}
    )
    backup = await _create(connect(clock), kinds=["scripts"])

    assert backup._files["scripts/broken/source.ax"] == b"this is not berry ((("
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "script_error", 1)
    ]
    assert _MARK not in repr(backup)
    assert _MARK not in backup.warnings[0].model_dump_json()


async def test_apps_that_are_no_scripts_are_not_read(connect: Connect) -> None:
    clock = _clock()
    clock.scripts.clear()
    backup = await _create(connect(clock), kinds=["scripts"])

    assert backup._files == {}
    assert clock.keys[-1] == "GET /api/v1/apps"


async def test_a_script_that_is_gone_when_it_is_read_is_a_warning(
    connect: Connect,
) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps/script/clock",
        lambda request: reply(
            404, {"error": {"code": "notFound", "message": "no such script"}}
        ),
    )
    backup = await _create(connect(clock), kinds=["scripts"])

    assert not any(name.startswith("scripts/clock/") for name in backup._files)
    assert "scripts/plain/source.ax" in backup._files
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "file_vanished", 1)
    ]


async def test_a_source_that_is_no_text_is_counted(connect: Connect) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps/script/plain",
        lambda request: reply(200, b"\xff\xfe\x00", **{"content-type": "text/plain"}),
    )
    backup = await _create(connect(clock), kinds=["scripts"])

    assert not any(name.startswith("scripts/plain/") for name in backup._files)
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "script_unreadable", 1)
    ]


@pytest.mark.parametrize(
    ("status", "code"), [(409, "scriptsOnHost"), (503, "unavailable")]
)
async def test_scripts_that_the_clock_cannot_give_make_a_skipped_kind(
    connect: Connect, status: int, code: str
) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps/script/plain",
        lambda request: reply(status, {"error": {"code": code, "message": "no"}}),
    )
    backup = await _create(connect(clock), kinds=["scripts", "settings"])

    assert [(n.kind, n.reason) for n in backup.skipped] == [("scripts", "unavailable")]
    assert not any(name.startswith("scripts/") for name in backup._files)
    assert "settings.json" in backup._files
    assert backup.warnings == ()


async def test_another_error_is_raised(connect: Connect) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps/clock/data",
        lambda request: reply(
            500, {"error": {"code": "internalError", "message": "x"}}
        ),
    )

    with pytest.raises(ApiError):
        await _create(connect(clock), kinds=["scripts"])


async def test_a_wrong_login_is_raised(connect: Connect) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps",
        lambda request: reply(401, {"error": {"code": "unauthorized", "message": "x"}}),
    )

    with pytest.raises(AuthenticationError):
        await _create(connect(clock), kinds=["scripts"])


async def test_a_sound_with_a_name_that_cannot_be_sent_again_is_counted(
    connect: Connect,
) -> None:
    clock = _clock()
    clock.scripts["clock"].sounds["bad name.mp3"] = _MP3
    backup = await _create(connect(clock), kinds=["scripts"])

    assert "scripts/clock/sounds/ding.mp3" in backup._files
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "name_not_portable", 1)
    ]


async def test_both_clients_make_the_same_backup() -> None:
    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        driver = driver_class(_clock(), "clock.invalid")
        try:
            results.append((await _create(driver, kinds=["scripts"])).to_bytes())
        finally:
            await driver.close()

    assert results[0] == results[1]


async def test_nothing_of_the_scripts_is_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _clock()
    clock.scripts["clock"].data = {"token": _MARK}
    clock.scripts["clock"].source = f"return nil # {_MARK}"
    with caplog.at_level(logging.DEBUG):
        backup = await _create(connect(clock), kinds=["scripts"])

    assert _MARK.encode() in backup._files["scripts/clock/data.json"]
    assert caplog.records
    for record in caplog.records:
        assert _MARK not in repr(record.__dict__)
    assert _MARK not in repr(backup)


async def test_another_conflict_is_the_error_of_one_script_only(
    connect: Connect,
) -> None:
    clock = _clock()
    clock.set(
        "GET /api/v1/apps/script/plain",
        lambda request: reply(409, {"error": {"code": "busy", "message": "no"}}),
    )
    backup = await _create(connect(clock), kinds=["scripts"])

    assert backup.skipped == ()
    assert "scripts/clock/source.ax" in backup._files
    assert not any(name.startswith("scripts/plain/") for name in backup._files)
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "script_unreadable", 1)
    ]


async def test_a_script_with_a_part_that_does_not_fit_is_left_out_as_a_whole(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("awtrixng._backup_collect.MAX_TOTAL_BYTES", 250)
    clock = _clock()
    clock.scripts["clock"].sounds = {"ding.mp3": _MP3 + bytes(300)}
    backup = await _create(connect(clock), kinds=["scripts"])

    assert not any(name.startswith("scripts/clock/") for name in backup._files)
    assert "scripts/plain/source.ax" in backup._files
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("scripts", "too_large", 1)
    ]
