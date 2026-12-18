"""Tests of the mapping of the system configuration and the Wi-Fi."""

import json
from collections.abc import Collection
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import _backup_firmware as firmware
from awtrixng._backup_firmware import FirmwareMapping, map_entries
from awtrixng._backup_restore import prepare
from awtrixng.models.backup import BACKUP_KINDS, BackupWarning
from tests.backup_archives import FULL_FILES, a_backup
from tests.firmware_zip import check_firmware_backup

_ALL = frozenset(BACKUP_KINDS)
# A text that is no real value, and that no other value of a test holds.
_MARK = "SYSTEMMARK-2958-wq"


def _map(
    system: dict[str, Any] | None,
    *,
    wanted: Collection[str] = _ALL,
    wifi_password: SecretStr | None = None,
    **files: bytes,
) -> FirmwareMapping:
    entries = dict(files)
    if system is not None:
        entries["system.json"] = json.dumps(system).encode()
    return map_entries(
        prepare(a_backup(entries), wanted), wanted, wifi_password=wifi_password
    )


def _json(mapping: FirmwareMapping, name: str) -> object:
    return json.loads(dict(mapping.entries)[name])


def test_the_wifi_goes_into_its_own_file_and_the_rest_into_the_system_file() -> None:
    mapping = _map({"wifiSsid": "net-a", "wifiPass": _MARK, "hostname": "clock-a"})

    assert [name for name, _ in mapping.entries] == [
        "config/wifi.json",
        "config/system.json",
    ]
    assert _json(mapping, "config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": _MARK,
    }
    assert _json(mapping, "config/system.json") == {"hostname": "clock-a"}
    assert mapping.categories == ["wifi", "settings"]
    assert mapping.contains_secrets is True
    assert mapping.warnings == []


def test_the_order_is_app_order_wifi_system_and_settings() -> None:
    mapping = map_entries(prepare(a_backup(FULL_FILES), _ALL), _ALL)

    names = [name for name, _ in mapping.entries]
    assert names[:4] == [
        "apploop.json",
        "config/wifi.json",
        "config/system.json",
        "config/settings.json",
    ]
    assert mapping.categories[:2] == ["wifi", "settings"]


def test_a_backup_without_the_wifi_password_has_no_wifi_file() -> None:
    mapping = _map({"wifiSsid": "net-a", "hostname": "clock-a"})

    assert [name for name, _ in mapping.entries] == ["config/system.json"]
    assert mapping.categories == ["settings"]
    assert mapping.contains_secrets is False
    assert mapping.warnings == [
        BackupWarning(kind="system", code="wifi_without_password", count=1)
    ]


def test_the_given_password_is_taken_for_a_backup_without_one() -> None:
    mapping = _map(
        {"wifiSsid": "net-a", "hostname": "clock-a"}, wifi_password=SecretStr(_MARK)
    )

    assert _json(mapping, "config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": _MARK,
    }
    assert mapping.contains_secrets is True
    assert mapping.warnings == []


def test_the_given_password_is_taken_before_the_one_of_the_backup() -> None:
    mapping = _map(
        {"wifiSsid": "net-a", "wifiPass": "old-pass-1"},
        wifi_password=SecretStr(_MARK),
    )

    assert _json(mapping, "config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": _MARK,
    }


@pytest.mark.parametrize("system", [{"hostname": "clock-a"}, {"wifiSsid": ""}])
def test_a_backup_without_a_network_name_has_no_wifi_file(
    system: dict[str, Any],
) -> None:
    mapping = _map(system, wifi_password=SecretStr(_MARK))

    assert "config/wifi.json" not in dict(mapping.entries)
    assert mapping.warnings == []
    assert mapping.contains_secrets is False


def test_a_system_configuration_of_only_the_wifi_has_no_system_file() -> None:
    mapping = _map({"wifiSsid": "net-a", "wifiPass": _MARK})

    assert [name for name, _ in mapping.entries] == ["config/wifi.json"]
    assert mapping.categories == ["wifi"]


def test_a_login_without_a_password_is_not_switched_on() -> None:
    mapping = _map({"hostname": "clock-a", "authEnabled": True, "authUser": "adm"})

    assert _json(mapping, "config/system.json") == {
        "hostname": "clock-a",
        "authUser": "adm",
    }
    assert mapping.warnings == [
        BackupWarning(kind="system", code="login_without_password", count=1)
    ]


def test_a_login_with_its_password_is_kept() -> None:
    system = {"authEnabled": True, "authUser": "adm", "authPass": _MARK}

    mapping = _map(system)

    assert _json(mapping, "config/system.json") == system
    assert mapping.contains_secrets is True
    assert mapping.warnings == []


def test_a_login_that_is_switched_off_is_kept() -> None:
    system = {"authEnabled": False, "authUser": "adm"}

    mapping = _map(system)

    assert _json(mapping, "config/system.json") == system
    assert mapping.contains_secrets is False


@pytest.mark.parametrize(
    "system",
    [
        {"mqttEnabled": True, "mqttHost": "broker.invalid", "mqttPass": _MARK},
        {"scriptHost": "host.invalid:8080", "scriptHostKey": "a" * 64},
    ],
)
def test_the_other_secrets_stay_in_the_system_file(system: dict[str, Any]) -> None:
    mapping = _map(system)

    assert _json(mapping, "config/system.json") == system
    assert mapping.contains_secrets is True


def test_a_script_host_without_its_key_is_left_out() -> None:
    mapping = _map({"hostname": "clock-a", "scriptHost": "host.invalid:8080"})

    assert _json(mapping, "config/system.json") == {"hostname": "clock-a"}
    assert mapping.contains_secrets is False
    assert mapping.warnings == [
        BackupWarning(kind="system", code="script_host_without_key", count=1)
    ]


def test_a_script_host_alone_leaves_no_system_file() -> None:
    mapping = _map({"scriptHost": "host.invalid"})

    assert mapping.entries == []
    assert mapping.warnings == [
        BackupWarning(kind="system", code="script_host_without_key", count=1)
    ]


def test_a_script_host_that_is_switched_off_is_kept() -> None:
    mapping = _map({"hostname": "clock-a", "scriptHost": ""})

    assert _json(mapping, "config/system.json") == {
        "hostname": "clock-a",
        "scriptHost": "",
    }
    assert mapping.warnings == []


def test_a_login_and_a_script_host_without_secrets_give_two_warnings() -> None:
    mapping = _map(
        {
            "hostname": "clock-a",
            "authEnabled": True,
            "authUser": "adm",
            "scriptHost": "host.invalid",
        }
    )

    assert _json(mapping, "config/system.json") == {
        "hostname": "clock-a",
        "authUser": "adm",
    }
    assert set(mapping.warnings) == {
        BackupWarning(kind="system", code="login_without_password", count=1),
        BackupWarning(kind="system", code="script_host_without_key", count=1),
    }


def test_the_system_configuration_is_left_out_if_it_is_not_wanted() -> None:
    mapping = _map(
        {"wifiSsid": "net-a", "wifiPass": _MARK},
        wanted=_ALL - {"system"},
        wifi_password=SecretStr(_MARK),
    )

    assert mapping == FirmwareMapping()


def test_a_system_file_over_64_kib_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(firmware, "MAX_METADATA_BYTES", 40)

    mapping = _map({"wifiSsid": "net-a", "wifiPass": "p", "hostname": "h" * 40})

    assert [name for name, _ in mapping.entries] == ["config/wifi.json"]
    assert mapping.warnings == [BackupWarning(kind="system", code="too_large", count=1)]


def test_no_secret_is_shown_by_the_mapping() -> None:
    system = {
        "wifiSsid": "net-a",
        "wifiPass": _MARK,
        "authEnabled": True,
        "authUser": "adm",
        "authPass": _MARK + "-auth",
    }

    mapping = _map(system, wifi_password=SecretStr(_MARK + "-given"))

    for shown in (
        repr(mapping),
        str(mapping),
        repr(mapping.warnings),
        repr(mapping.categories),
    ):
        assert _MARK not in shown


def test_the_files_of_the_system_make_entries_that_the_clock_reads() -> None:
    mapping = map_entries(prepare(a_backup(FULL_FILES), _ALL), _ALL)
    manifest = firmware.firmware_manifest(a_backup().created_at, mapping.categories)

    backup = check_firmware_backup(
        firmware.write_stored_archive(manifest, mapping.entries)
    )

    assert backup.json("config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": "wifi-pass-1",
    }
    assert backup.json("config/system.json") == {
        "hostname": "clock-a",
        "authEnabled": True,
        "authUser": "adm",
        "authPass": "auth-pass-1",
    }
