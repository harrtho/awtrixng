"""Tests of the system configuration that ``restore_backup`` writes with ``system=True``."""

import logging
from typing import Any

import pytest

from awtrixng import AuthenticationError, BackupRestoreError, BackupRestoreResult
from tests.answers import TC002_CAPABILITIES
from tests.backup_archives import a_backup
from tests.backup_clock import BackupClock, reply, storage
from tests.clients import Connect, Driver, resolve

_SECRET = "SYSTEMSECRET-9917-hw"
_FULL = (
    b'{"wifiSsid":"net-a","wifiPass":"SYSTEMSECRET-9917-hw","hostname":"clock-a",'
    b'"authEnabled":true,"authUser":"adm","authPass":"auth-pass-1","tz":"CET-1"}'
)


async def _restore(clock: Driver, backup: Any, **options: Any) -> BackupRestoreResult:
    options.setdefault("confirm", True)
    return await resolve(clock.client.maintenance.restore_backup(backup, **options))


def _writes(clock: BackupClock) -> list[str]:
    return [key for key in clock.keys if not key.startswith("GET ")]


async def test_the_system_configuration_is_written_with_the_option(
    connect: Connect,
) -> None:
    clock = BackupClock()

    result = await _restore(
        connect(clock), a_backup({"system.json": _FULL}), system=True
    )

    assert clock.system_changes == [
        {
            "wifiSsid": "net-a",
            "wifiPass": _SECRET,
            "hostname": "clock-a",
            "authEnabled": True,
            "authUser": "adm",
            "authPass": "auth-pass-1",
            "tz": "CET-1",
        }
    ]
    assert result.applied == {"system": 1}
    assert result.login_changed is True
    assert result.wifi_changed is True
    assert result.restart_needed is True
    assert not [k for k in _writes(clock) if "reboot" in k or "restart" in k]


async def test_without_the_option_the_system_configuration_is_not_sent(
    connect: Connect,
) -> None:
    clock = BackupClock()

    result = await _restore(connect(clock), a_backup({"system.json": _FULL}))

    assert clock.requests == []
    assert [(s.kind, s.reason) for s in result.skipped] == [("system", "not_requested")]
    assert result.restart_needed is False


async def test_a_change_without_login_or_wifi_sets_only_the_restart_flag(
    connect: Connect,
) -> None:
    clock = BackupClock()

    result = await _restore(
        connect(clock), a_backup({"system.json": b'{"tz":"CET-1"}'}), system=True
    )

    assert result.login_changed is False
    assert result.wifi_changed is False
    assert result.restart_needed is True


async def test_a_clock_of_another_platform_is_left_alone(connect: Connect) -> None:
    clock = BackupClock({"GET /api/v1/capabilities": reply(200, TC002_CAPABILITIES)})

    result = await _restore(
        connect(clock), a_backup({"system.json": _FULL}), system=True
    )

    assert [(s.kind, s.reason) for s in result.skipped] == [
        ("system", "platform_mismatch")
    ]
    assert result.applied == {}
    assert result.restart_needed is False
    assert _writes(clock) == []


async def test_the_system_configuration_is_written_last(connect: Connect) -> None:
    clock = BackupClock()
    files = {"system.json": _FULL, "settings.json": b'{"brightness":20}'}

    await _restore(connect(clock), a_backup(files), system=True)

    assert _writes(clock) == ["PATCH /api/v1/settings", "PUT /api/v1/system"]


async def test_a_refused_system_configuration_is_a_failure_without_values(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = BackupClock()
    clock.set(
        "PUT /api/v1/system",
        lambda r: reply(
            422, {"error": {"code": "invalidValue", "message": _SECRET, "field": "x"}}
        ),
    )
    caplog.set_level(logging.DEBUG)

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup({"system.json": _FULL}), system=True)

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("system", "rejected", 422)
    ]
    assert result.login_changed is False
    assert result.restart_needed is False
    for text in (str(caught.value), repr(caught.value), repr(result), caplog.text):
        assert _SECRET not in text
        assert "auth-pass-1" not in text


async def test_a_clock_that_refuses_the_capabilities_is_a_failure_and_no_abort(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set(
        "GET /api/v1/capabilities",
        lambda r: reply(500, {"error": {"code": "internal", "message": _SECRET}}),
    )

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup({"system.json": _FULL}), system=True)

    result = caught.value.result
    assert result.aborted is False
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("system", "rejected", 500)
    ]
    assert caught.value.__cause__ is None
    assert _writes(clock) == []
    assert _SECRET not in str(caught.value) + repr(result)


async def test_a_refused_login_while_the_capabilities_are_read_is_the_error_itself(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set(
        "GET /api/v1/capabilities",
        lambda r: reply(401, {"error": {"code": "unauthorized", "message": "x"}}),
    )

    with pytest.raises(AuthenticationError):
        await _restore(connect(clock), a_backup({"system.json": _FULL}), system=True)


async def test_a_configuration_that_is_applied_but_not_saved_counts_as_applied(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = BackupClock()
    clock.set("PUT /api/v1/system", storage("applied, not saved yet"))
    caplog.set_level(logging.DEBUG)

    result = await _restore(
        connect(clock), a_backup({"system.json": _FULL}), system=True
    )

    assert result.applied == {"system": 1}
    assert result.login_changed is True
    assert result.wifi_changed is True
    assert result.restart_needed is True
    assert [(w.kind, w.code, w.count) for w in result.warnings] == [
        ("system", "not_persisted", 1)
    ]
    assert result.failures == ()
    for text in (repr(result), caplog.text):
        assert _SECRET not in text
        assert "auth-pass-1" not in text


async def test_a_full_storage_that_refuses_the_configuration_is_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("PUT /api/v1/system", storage("storage full"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup({"system.json": _FULL}), system=True)

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("system", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.login_changed is False
    assert result.wifi_changed is False
    assert result.restart_needed is False
    assert result.warnings == ()


async def test_an_unsaved_answer_to_the_read_of_the_capabilities_is_a_failure(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.set("GET /api/v1/capabilities", storage("applied, not saved yet"))

    with pytest.raises(BackupRestoreError) as caught:
        await _restore(connect(clock), a_backup({"system.json": _FULL}), system=True)

    result = caught.value.result
    assert [(f.kind, f.reason, f.status) for f in result.failures] == [
        ("system", "rejected", 507)
    ]
    assert result.applied == {}
    assert result.warnings == ()
    assert result.restart_needed is False
    assert _writes(clock) == []
