"""Tests of the system configuration that create_backup reads, with and without secrets."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import Backup, SystemConfig, SystemUpdate
from awtrixng._requests.system import update_system
from tests.answers import SYSTEM_LINUX
from tests.backup_clock import BackupClock
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve

_SECRET_KEYS = ("wifiPass", "mqttPass", "authPass", "scriptHostKey")
_MARK = "SYSTEMMARK-1186-ju"


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the time of the backup the same, so that two backups compare equal."""
    monkeypatch.setattr(
        "awtrixng._backup_collect._now",
        lambda: datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC),
    )


async def _create(clock: Driver, **options: Any) -> Backup:
    return await resolve(clock.client.maintenance.create_backup(**options))


def _system(backup: Backup) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(backup._files["system.json"])
    return document


async def test_the_system_configuration_is_read_in_the_form_the_clock_takes_back(
    connect: Connect,
) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["system"])

    body = update_system(
        SystemUpdate.model_validate(SYSTEM_LINUX, by_name=False)
    ).json_body
    assert _system(backup) == body
    assert backup.contains_secrets is False
    assert backup.skipped == ()
    assert backup.warnings == ()


async def test_without_the_option_no_secret_is_asked_for_or_kept(
    connect: Connect,
) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["system"])

    assert clock.keys[-1] == "GET /api/v1/system"
    assert all("secrets" not in str(request.url) for request in clock.requests)
    assert not set(_SECRET_KEYS) & set(_system(backup))
    assert b"pass-1" not in backup.to_bytes()
    assert b"pass-1" not in repr(backup._files).encode()


async def test_a_secret_that_the_clock_sends_unasked_is_dropped(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.leak_secrets = True
    backup = await _create(connect(clock), kinds=["system"])

    assert not set(_SECRET_KEYS) & set(_system(backup))
    assert backup.contains_secrets is False
    assert b"pass-1" not in backup.to_bytes()


async def test_with_the_option_the_secrets_are_asked_for_and_kept_in_plain_text(
    connect: Connect,
) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    assert clock.keys[-1] == "GET /api/v1/system?secrets=1"
    document = _system(backup)
    assert document["wifiPass"] == "wifi-pass-1"
    assert document["mqttPass"] == "mqtt-pass-1"
    assert document["authPass"] == "auth-pass-1"
    assert document["scriptHostKey"] == "a" * 64
    assert backup.contains_secrets is True
    assert Backup.from_bytes(backup.to_bytes()).contains_secrets is True


async def test_the_secrets_stay_out_of_everything_but_the_bytes(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = BackupClock()
    clock.system_secrets["wifiPass"] = _MARK
    with caplog.at_level(logging.DEBUG):
        backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    assert _MARK.encode() in backup._files["system.json"]
    for text in (
        repr(backup),
        str(backup),
        repr(backup.warnings),
        repr(backup.skipped),
    ):
        assert _MARK not in text
    assert caplog.records
    for record in caplog.records:
        assert _MARK not in repr(record.__dict__)
        assert _MARK not in record.getMessage()


async def test_an_empty_secret_is_not_kept(connect: Connect) -> None:
    clock = BackupClock()
    clock.system_secrets.update({"wifiPass": "", "mqttPass": ""})
    backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    document = _system(backup)
    assert "wifiPass" not in document
    assert "mqttPass" not in document
    assert document["authPass"] == "auth-pass-1"
    assert backup.contains_secrets is True


async def test_secrets_that_are_all_empty_do_not_mark_the_backup(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.system_secrets = {key: "" for key in _SECRET_KEYS}
    backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    assert backup.contains_secrets is False


async def test_a_key_of_the_script_host_without_a_host_is_not_kept(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.system["scriptHost"] = ""
    backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    assert "scriptHostKey" not in _system(backup)
    assert _system(backup)["scriptHost"] == ""


async def test_the_keys_that_the_clock_refuses_or_lacks_are_not_kept(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.system.update({"wifiSsid": "", "mqttHost": None, "unknownKey": 5})
    clock.system["panelStart"] = "middle"
    backup = await _create(connect(clock), kinds=["system"])

    document = _system(backup)
    assert "wifiSsid" not in document
    assert "mqttHost" not in document
    assert "unknownKey" not in document
    assert "panelStart" not in document
    assert [(n.kind, n.code, n.count) for n in backup.warnings] == [
        ("system", "value_not_portable", 1)
    ]


async def test_a_configuration_without_a_key_that_can_be_kept_is_skipped(
    connect: Connect,
) -> None:
    clock = BackupClock()
    clock.system = {"wifiSsid": "", "unknownKey": 1}
    backup = await _create(connect(clock), kinds=["system"])

    assert backup._files == {}
    assert [(n.kind, n.reason) for n in backup.skipped] == [("system", "unreadable")]


async def test_the_kept_form_is_taken_by_the_update_model(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["system"], include_secrets=True)

    update = SystemUpdate.model_validate(_system(backup))
    assert update.wifi_ssid == "net-a"
    assert isinstance(update.wifi_pass, SecretStr)
    assert update.wifi_pass.get_secret_value() == "wifi-pass-1"
    assert SystemConfig.model_validate(clock.system).wifi_ssid == "net-a"


async def test_both_clients_make_the_same_backup() -> None:
    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        driver = driver_class(BackupClock(), "clock.invalid")
        try:
            results.append(
                (
                    await _create(driver, kinds=["system"], include_secrets=True)
                ).to_bytes()
            )
        finally:
            await driver.close()

    assert results[0] == results[1]
