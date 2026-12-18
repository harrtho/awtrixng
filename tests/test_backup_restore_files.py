"""Tests of the files and the scripts that ``maintenance.restore_backup`` writes."""

import hashlib
import logging
from typing import Any

import httpx
import pytest

from awtrixng import (
    AuthenticationError,
    BackupRestoreError,
    BackupRestoreResult,
    ConnectionFailed,
)
from awtrixng._backup_restore import _built, _Outcome, plan_restore_backup, prepare
from tests.backup_archives import FULL_FILES, MP3, SOURCE, a_backup
from tests.backup_clock import BackupClock, Script, reply, storage
from tests.clients import Connect, Driver, resolve

_MARK = "RESTOREMARK-5521-qz"
_FIELD = {
    "key": "who",
    "type": "text",
    "label": "Name",
    "default": "World",
    "value": "Zed",
}
_NUMBER = {"key": "every", "type": "number", "label": "R", "default": 15, "value": 30}
_FILES = {
    name: content
    for name, content in FULL_FILES.items()
    if "/" in name or name == "icon-origins.json"
}


async def _restore(clock: Driver, backup: Any, **options: Any) -> BackupRestoreResult:
    options.setdefault("confirm", True)
    return await resolve(clock.client.maintenance.restore_backup(backup, **options))


def _writes(clock: BackupClock) -> list[str]:
    return [key for key in clock.keys if not key.startswith("GET ")]


def _target() -> BackupClock:
    clock = BackupClock()
    clock.scripts = {}
    return clock


async def test_files_and_scripts_are_written_to_an_empty_clock(
    connect: Connect,
) -> None:
    clock = _target()

    result = await _restore(
        connect(clock), a_backup(_FILES), kinds=["icons", "melodies", "palettes"]
    )

    assert clock.folders["ICONS"] == {
        "mail.gif": FULL_FILES["ICONS/mail.gif"],
        "b.gif": FULL_FILES["ICONS/b.gif"],
    }
    assert clock.folders["MELODIES"] == {"tune.txt": FULL_FILES["MELODIES/tune.txt"]}
    assert clock.folders["PALETTES"] == {"warm": FULL_FILES["PALETTES/warm"]}
    assert "MP3" not in clock.folders
    assert clock.scripts == {}
    assert result.applied == {"icons": 2, "melodies": 1, "palettes": 1}
    assert result.failures == ()
    assert result.dry_run is False


async def test_everything_of_the_files_and_scripts_is_restored_in_order(
    connect: Connect,
) -> None:
    clock = _target()
    kinds = ["icons", "icon_origins", "melodies", "palettes", "mp3", "scripts"]

    result = await _restore(connect(clock), a_backup(_FILES), kinds=kinds)

    assert result.applied == {
        "icons": 2,
        "icon_origins": 1,
        "melodies": 1,
        "palettes": 1,
        "mp3": 1,
        "scripts": 2,
    }
    assert clock.folders["MP3"] == {"ding.mp3": MP3}
    assert len(clock.origins) == 1
    assert clock.scripts["clock"].source == SOURCE
    assert clock.scripts["clock"].sounds == {"ding.mp3": MP3}
    assert clock.scripts["plain"].source == "return nil"
    order = [key.split("?")[0] for key in _writes(clock)]
    assert order[:2] == ["POST /api/v1/files"] * 2
    assert order.index("PUT /api/v1/icons/origins") == 2
    assert order[3:6] == ["POST /api/v1/files"] * 3
    assert order[6].startswith("PUT /api/v1/apps/script/")


async def test_the_settings_data_and_sounds_of_a_script_are_written(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {"clock": Script(source=SOURCE, config=[_FIELD, _NUMBER])}

    result = await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    script = clock.scripts["clock"]
    assert [f["value"] for f in script.config] == ["Ada", 30]
    assert script.data == {"best": [1, 2], "starts": 3}
    assert script.sounds == {"ding.mp3": MP3}
    assert result.applied == {"scripts": 2}
    assert clock.bodies("PATCH /api/v1/apps/clock/config") == [{"who": "Ada"}]


async def test_what_the_clock_holds_already_is_not_written_again(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {
        "clock": Script(
            source=SOURCE,
            config=[{**_FIELD, "value": "Ada"}, _NUMBER],
            data={"best": [1, 2], "starts": 3},
            sounds={"ding.mp3": MP3},
        ),
        "plain": Script(source="return nil"),
    }

    result = await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    assert _writes(clock) == []
    assert result.applied == {"scripts": 2}


async def test_a_script_that_differs_is_installed_again(connect: Connect) -> None:
    clock = _target()
    clock.scripts = {"plain": Script(source="return 1")}

    await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    assert clock.scripts["plain"].source == "return nil"
    assert clock.keys.count("PUT /api/v1/apps/script/plain") == 1


async def test_a_restore_merges_and_deletes_nothing(connect: Connect) -> None:
    clock = _target()
    clock.folders = {"ICONS": {"own.gif": b"GIF89a"}}
    clock.scripts = {"own": Script(source="return 2")}

    await _restore(connect(clock), a_backup(_FILES), kinds=["icons", "scripts"])

    assert clock.folders["ICONS"]["own.gif"] == b"GIF89a"
    assert clock.scripts["own"].source == "return 2"
    assert not [key for key in _writes(clock) if key.startswith("DELETE")]


async def test_a_script_with_an_error_is_a_warning_and_not_a_failure(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {"plain": Script(source="x", error={"message": _MARK, "line": 1})}

    result = await _restore(
        connect(clock), a_backup({"scripts/plain/source.ax": b"y"}), kinds=["scripts"]
    )

    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("scripts", "script_error", 1)
    ]
    assert _MARK not in repr(result)


async def test_the_confirmation_is_checked_before_anything_is_sent(
    connect: Connect,
) -> None:
    clock = _target()

    with pytest.raises(Exception, match="confirm") as caught:
        await _restore(connect(clock), a_backup(_FILES), confirm=False)

    assert type(caught.value).__name__ == "ConfirmationRequiredError"
    assert clock.requests == []


async def test_a_refused_file_is_recorded_and_the_restore_goes_on(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set(
        "POST /api/v1/files?dir=/ICONS",
        lambda r: (
            reply(
                413,
                {"error": {"code": "payloadTooLarge", "message": _MARK}},
            )
            if b"b.gif" in r.content
            else reply(200, {"ok": True})
        ),
    )

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(_FILES), kinds=["icons", "melodies"])

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("icons", "too_large", 413)
    ]
    assert result.applied == {"icons": 1, "melodies": 1}
    assert result.aborted is False
    assert "MELODIES" in clock.folders
    for text in (str(caught.value), repr(caught.value), repr(result)):
        assert _MARK not in text
        assert "b.gif" not in text


async def test_a_clock_that_refuses_a_script_keeps_the_others(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set(
        "PUT /api/v1/apps/script/clock",
        reply(422, {"error": {"code": "invalidValue", "message": "no"}}),
    )

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    result = caught.value.result
    assert [(f.kind, f.reason) for f in result.failures] == [("scripts", "rejected")]
    assert "plain" in clock.scripts
    assert result.applied == {"scripts": 1}


async def test_a_script_that_is_applied_but_not_saved_counts_as_applied(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set("PUT /api/v1/apps/script/plain", storage("applied, not saved yet"))

    result = await _restore(
        connect(clock), a_backup({"scripts/plain/source.ax": b"y"}), kinds=["scripts"]
    )

    assert result.applied == {"scripts": 1}
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("scripts", "not_persisted", 1)
    ]
    assert result.failures == ()


async def test_each_unsaved_file_of_a_script_is_a_warning_and_the_script_counts_once(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {
        "clock": Script(
            source="return 1", config=[_FIELD, _NUMBER], sounds={"ding.mp3": b"old"}
        )
    }
    writes = [
        "PUT /api/v1/apps/script/clock",
        "PATCH /api/v1/apps/clock/config",
        "PATCH /api/v1/apps/clock/data",
        "POST /api/v1/apps/script/clock/sounds",
    ]
    for key in writes:
        clock.set(key, storage("applied, not saved yet"))
    files = {name: data for name, data in _FILES.items() if "scripts/clock/" in name}

    result = await _restore(connect(clock), a_backup(files), kinds=["scripts"])

    assert _writes(clock) == writes
    assert result.applied == {"scripts": 1}
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("scripts", "not_persisted", 4)
    ]
    assert result.failures == ()


async def test_an_unsaved_sound_of_a_script_counts_as_applied(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {"clock": Script(source=SOURCE, sounds={"ding.mp3": b"old"})}
    clock.set(
        "POST /api/v1/apps/script/clock/sounds", storage("applied, not saved yet")
    )
    files = {
        "scripts/clock/source.ax": SOURCE.encode(),
        "scripts/clock/sounds/ding.mp3": MP3,
    }

    result = await _restore(connect(clock), a_backup(files), kinds=["scripts"])

    assert _writes(clock) == ["POST /api/v1/apps/script/clock/sounds"]
    assert result.applied == {"scripts": 1}
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("scripts", "not_persisted", 1)
    ]
    assert result.failures == ()


async def test_an_unsaved_answer_to_the_read_of_a_script_is_a_failure(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set("GET /api/v1/apps/script/plain", storage("applied, not saved yet"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock),
            a_backup({"scripts/plain/source.ax": b"y"}),
            kinds=["scripts"],
        )

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("scripts", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()
    assert _writes(clock) == []


@pytest.mark.parametrize(
    ("status", "code"), [(409, "scriptsOnHost"), (503, "unavailable")]
)
async def test_a_clock_without_scripts_skips_them(
    connect: Connect, status: int, code: str
) -> None:
    clock = _target()

    def answer(request: httpx.Request) -> httpx.Response:
        return reply(status, {"error": {"code": code, "message": "x"}})

    clock.set("GET /api/v1/apps/script/clock", answer)
    clock.set("GET /api/v1/apps/script/plain", answer)

    result = await _restore(
        connect(clock), a_backup(_FILES), kinds=["scripts", "icons"]
    )

    assert [(s.kind, s.reason) for s in result.skipped] == [("scripts", "unavailable")]
    assert result.applied == {"icons": 2}
    assert not [k for k in _writes(clock) if "/apps/" in k]


async def test_a_lost_connection_after_a_write_stops_with_the_result(
    connect: Connect,
) -> None:
    clock = _target()
    sent = 0

    def lost(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        if sent == 2:
            raise httpx.ConnectError(_MARK)
        return reply(200, {"ok": True})

    clock.set("POST /api/v1/files?dir=/ICONS", lost)

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(_FILES), kinds=["icons", "melodies"])

    assert isinstance(caught.value.__cause__, ConnectionFailed)
    assert caught.value.result.aborted is True
    assert caught.value.result.applied == {"icons": 1}
    assert "MELODIES" not in clock.folders
    assert _MARK not in str(caught.value)


async def test_a_lost_connection_before_a_write_raises_that_error(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set(
        "GET /api/v1/apps/script/plain",
        lambda r: reply(401, {"error": {"code": "unauthorized", "message": "x"}}),
    )

    with pytest.raises(AuthenticationError):
        await _restore(
            connect(clock),
            a_backup({"scripts/plain/source.ax": b"y"}),
            kinds=["scripts"],
        )

    assert _writes(clock) == []


async def test_an_unreadable_answer_is_a_failure_without_its_text(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set("PUT /api/v1/apps/script/plain", reply(200, b"<html>" + _MARK.encode()))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(
            connect(clock),
            a_backup({"scripts/plain/source.ax": b"y"}),
            kinds=["scripts"],
        )

    assert [(f.reason, f.status) for f in caught.value.result.failures] == [
        ("invalid_response", None)
    ]
    assert _MARK not in repr(caught.value.result)


async def test_nothing_is_logged_with_a_name_or_a_value(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _target()
    files = {
        f"ICONS/{_MARK}.gif": b"GIF89a",
        "scripts/plain/source.ax": f"return nil # {_MARK}".encode(),
    }
    caplog.set_level(logging.DEBUG)

    await _restore(connect(clock), a_backup(files), kinds=["icons", "scripts"])

    assert _MARK not in caplog.text


async def test_a_backup_is_checked_before_the_first_request(connect: Connect) -> None:
    clock = _target()
    files = {"ICONS/a.gif": b"GIF89a", "scripts/s/config.json": b"[1]"}

    with pytest.raises(Exception, match="backup") as caught:
        await _restore(connect(clock), a_backup(files))

    assert type(caught.value).__name__ == "BackupFormatError"
    assert clock.requests == []


async def test_the_sound_is_written_when_its_hash_differs(connect: Connect) -> None:
    clock = _target()
    clock.scripts = {"clock": Script(source=SOURCE, sounds={"ding.mp3": b"old"})}

    await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    assert clock.scripts["clock"].sounds["ding.mp3"] == MP3
    assert hashlib.sha256(MP3).hexdigest() != hashlib.sha256(b"old").hexdigest()


async def test_a_lost_connection_at_the_first_write_raises_that_error(
    connect: Connect,
) -> None:
    clock = _target()

    def lost(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(_MARK)

    clock.set("POST /api/v1/files?dir=/ICONS", lost)

    with pytest.raises(ConnectionFailed):
        await _restore(connect(clock), a_backup(_FILES), kinds=["icons"])

    assert _writes(clock) == ["POST /api/v1/files?dir=/ICONS"]


async def test_a_refused_login_at_the_first_write_raises_that_error(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set(
        "POST /api/v1/files?dir=/ICONS",
        lambda r: reply(401, {"error": {"code": "unauthorized", "message": "x"}}),
    )

    with pytest.raises(AuthenticationError):
        await _restore(connect(clock), a_backup(_FILES), kinds=["icons"])


async def test_a_part_that_fails_does_not_keep_the_other_parts_from_being_written(
    connect: Connect,
) -> None:
    clock = _target()
    clock.scripts = {"clock": Script(source=SOURCE, config=[_FIELD, _NUMBER])}
    clock.set(
        "PATCH /api/v1/apps/clock/config",
        lambda r: reply(
            422, {"error": {"code": "invalidValue", "message": "x", "field": "who"}}
        ),
    )

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("scripts", "rejected", 422)
    ]
    assert clock.scripts["clock"].data == {"best": [1, 2], "starts": 3}
    assert clock.scripts["clock"].sounds == {"ding.mp3": MP3}
    assert result.applied == {"scripts": 1}


async def test_a_script_that_is_not_installed_gets_no_other_part(
    connect: Connect,
) -> None:
    clock = _target()
    clock.set(
        "PUT /api/v1/apps/script/clock",
        reply(422, {"error": {"code": "invalidValue", "message": "no"}}),
    )

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(_FILES), kinds=["scripts"])

    assert len(caught.value.result.failures) == 1
    assert [k for k in clock.keys if "/apps/clock/" in k] == []


async def test_a_script_that_is_absent_gets_no_other_part_after_the_first_miss(
    connect: Connect,
) -> None:
    clock = _target()
    files = {
        "scripts/gone/config.json": b'{"who":"Ada"}',
        "scripts/gone/data.json": b'{"a":1}',
    }

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup(files), kinds=["scripts"])

    assert [(f.reason, f.status) for f in caught.value.result.failures] == [
        ("rejected", 404)
    ]
    assert "GET /api/v1/apps/gone/data" not in clock.keys


@pytest.mark.parametrize("status", [404, 409, 503])
async def test_a_clock_without_mp3_skips_the_kind_and_stops_uploading(
    connect: Connect, status: int
) -> None:
    clock = _target()
    files = {"MP3/a.mp3": MP3, "MP3/b.mp3": MP3, "ICONS/a.gif": b"GIF89a"}
    clock.set(
        "POST /api/v1/files?dir=/MP3",
        lambda r: reply(status, {"error": {"code": "notSupported", "message": "x"}}),
    )

    result = await _restore(connect(clock), a_backup(files), kinds=["mp3", "icons"])

    assert [(s.kind, s.reason) for s in result.skipped] == [("mp3", "unsupported")]
    assert result.failures == ()
    assert result.applied == {"icons": 1}
    assert clock.keys.count("POST /api/v1/files?dir=/MP3") == 1


async def test_an_mp3_file_is_uploaded_whatever_the_clock_reports(
    connect: Connect,
) -> None:
    clock = _target()

    result = await _restore(connect(clock), a_backup({"MP3/a.mp3": MP3}), kinds=["mp3"])

    assert clock.folders["MP3"] == {"a.mp3": MP3}
    assert result.applied == {"mp3": 1}


def test_a_request_that_cannot_be_built_is_an_invalid_failure() -> None:
    outcome = _Outcome([])

    def refuses() -> None:
        raise ValueError(_MARK)

    assert _built(outcome, "icons", "ICONS/x.gif", refuses) is None
    assert [(f.kind, f.reason, f.status) for f in outcome.failures] == [
        ("icons", "invalid", None)
    ]
    assert _MARK not in repr(outcome.failures)


def test_nothing_of_the_content_is_in_the_repr_of_what_was_prepared() -> None:
    files = {
        "apploop.json": f'{{"order":["{_MARK}"],"disabled":[]}}'.encode(),
        f"ICONS/{_MARK}.gif": b"GIF89a",
        "scripts/plain/source.ax": f"return nil -- {_MARK}".encode(),
        "scripts/plain/config.json": f'{{"who":"{_MARK}"}}'.encode(),
        "scripts/plain/sounds/ding.mp3": MP3 + _MARK.encode(),
    }
    prepared = prepare(a_backup(files), {"app_order", "icons", "scripts"})

    assert _MARK not in repr(prepared)
    assert _MARK not in repr(prepared.scripts["plain"])
    assert _MARK not in repr(_Outcome([]))


async def test_the_backup_is_checked_in_a_thread_on_the_async_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import threading

    from awtrixng import AsyncAwtrixClient

    seen: list[int] = []
    real = plan_restore_backup

    def spy(*arguments: Any, **options: Any) -> Any:
        seen.append(threading.get_ident())
        return real(*arguments, **options)

    monkeypatch.setattr("awtrixng._resources.maintenance.plan_restore_backup", spy)
    transport = httpx.MockTransport(_target())
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        await client.maintenance.restore_backup(a_backup(_FILES), dry_run=True)

    assert seen
    assert seen[0] != threading.get_ident()
