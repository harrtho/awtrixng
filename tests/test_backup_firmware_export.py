"""Tests of ``Backup.to_firmware_zip`` and ``FirmwareExport``, on both clients."""

import copy
import dataclasses
import json
import pickle
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import Backup, BackupError, BackupFormatError, BackupWarning
from tests.backup_archives import FULL_FILES, GIF, MP3, ORIGIN, SOURCE, a_backup
from tests.backup_clock import BackupClock, Script, reply
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve
from tests.firmware_zip import FirmwareBackup, check_firmware_backup

_NOW = datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC)
# A text that is no real value, and that no other value of a test holds.
_MARK = "EXPORTMARK-8406-hn"
_posix = pytest.mark.skipif(
    sys.platform == "win32", reason="the rights of a file are those of Unix"
)
_links = pytest.mark.skipif(sys.platform == "win32", reason="links need rights")


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("awtrixng._backup_collect._now", lambda: _NOW)


def _filled_clock() -> BackupClock:
    clock = BackupClock()
    clock.folders = {
        "ICONS": {"mail.gif": GIF},
        "MELODIES": {"tune.txt": b"tune:d=4,o=5,b=100:e,c"},
        "PALETTES": {"warm": b"FF0000\n00FF00\n"},
        "MP3": {"ding.mp3": MP3},
    }
    clock.origins = [ORIGIN]
    clock.apploop = b'{"order":["Time","clock"],"disabled":["Date"]}'
    clock.stations = [{"name": "A", "url": "http://a.invalid/s"}]
    clock.scripts = {
        "clock": Script(
            source=SOURCE,
            config=[
                {
                    "key": "who",
                    "type": "text",
                    "label": "Name",
                    "default": "World",
                    "value": "Ada",
                }
            ],
            data={"starts": 3},
            sounds={"ding.mp3": MP3},
        )
    }
    return clock


def _restore_upload(request: httpx.Request) -> bytes:
    """Return the content of the part ``file`` of a multipart body."""
    boundary = request.headers["Content-Type"].partition("boundary=")[2].encode()
    for part in request.content.split(b"--" + boundary):
        head, _, body = part.partition(b"\r\n\r\n")
        if b'name="file"' in head:
            return body.removesuffix(b"\r\n")
    raise AssertionError("the body has no part named file")


class _RestoringClock(BackupClock):
    """A made-up clock that reads a restore with the own reader of the tests."""

    def __init__(self) -> None:
        super().__init__()
        self.restored: list[FirmwareBackup] = []
        self.set("POST /api/v1/restore", self._restore)

    def _restore(self, request: httpx.Request) -> httpx.Response:
        backup = check_firmware_backup(_restore_upload(request))
        self.restored.append(backup)
        names = list(backup.entries)
        applied = {
            "wifi": int("config/wifi.json" in names),
            "system": int("config/system.json" in names),
            "settings": int("config/settings.json" in names),
            "appLoop": int("apploop.json" in names),
            "icons": sum(name.startswith("ICONS/") for name in names),
            "scripts": sum(name.endswith(".ax") for name in names),
            "skipped": 0,
        }
        return reply(200, {"ok": True, "applied": applied, "warnings": []})


async def _backup(clock: Driver, **options: Any) -> Backup:
    return await resolve(clock.client.maintenance.create_backup(**options))


# The export of a backup of a clock.


async def test_a_backup_of_a_clock_is_exported_as_the_clock_reads_it(
    connect: Connect,
) -> None:
    backup = await _backup(connect(_filled_clock()))

    export = backup.to_firmware_zip()

    read = check_firmware_backup(export.data)
    assert read.manifest == {
        "app": "awtrix-ng",
        "backupFormat": 1,
        "createdAt": "2026-12-17T09:30:15Z",
        "categories": list(export.categories),
    }
    assert list(read.entries) == [
        "apploop.json",
        "config/settings.json",
        "ICONS/mail.gif",
        "config/icon-origins.json",
        "MELODIES/tune.txt",
        "PALETTES/warm",
        "MP3/ding.mp3",
        "radio.json",
        "SCRIPTS/clock.ax",
        "SCRIPTS/clock.store.json",
        "SCRIPTS/clock/ding.mp3",
    ]
    assert export.categories == (
        "settings",
        "icons",
        "melodies",
        "palettes",
        "mp3",
        "radio",
        "scripts",
        "apporder",
    )
    assert read.json("SCRIPTS/clock.store.json") == {"starts": 3, "who": "Ada"}
    assert read.entries["SCRIPTS/clock.ax"] == SOURCE.encode()
    assert export.warnings == ()
    assert export.contains_secrets is False


async def test_the_system_configuration_is_exported_only_with_system(
    connect: Connect,
) -> None:
    backup = await _backup(connect(_filled_clock()), include_secrets=True)

    without = check_firmware_backup(backup.to_firmware_zip().data)
    with_system = backup.to_firmware_zip(system=True)
    read = check_firmware_backup(with_system.data)

    assert "config/system.json" not in without.entries
    assert "config/wifi.json" not in without.entries
    assert read.json("config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": "wifi-pass-1",
    }
    system = read.json("config/system.json")
    assert isinstance(system, dict)
    assert "wifiSsid" not in system
    assert "wifiPass" not in system
    assert system["authPass"] == "auth-pass-1"
    assert with_system.categories[:2] == ("wifi", "settings")
    assert with_system.contains_secrets is True
    assert with_system.warnings == ()


async def test_a_backup_without_secrets_leaves_out_the_wifi_the_login_and_the_host(
    connect: Connect,
) -> None:
    backup = await _backup(connect(_filled_clock()))

    export = backup.to_firmware_zip(system=True)
    read = check_firmware_backup(export.data)

    assert "config/wifi.json" not in read.entries
    system = read.json("config/system.json")
    assert isinstance(system, dict)
    assert not {"authEnabled", "authPass", "scriptHost", "scriptHostKey"} & set(system)
    assert system["authUser"] == "user-b"
    assert set(export.warnings) == {
        BackupWarning(kind="system", code="wifi_without_password", count=1),
        BackupWarning(kind="system", code="login_without_password", count=1),
        BackupWarning(kind="system", code="script_host_without_key", count=1),
    }
    assert export.contains_secrets is False


@pytest.mark.parametrize("password", [_MARK, SecretStr(_MARK)])
async def test_a_given_wifi_password_completes_a_backup_without_secrets(
    connect: Connect, password: str | SecretStr
) -> None:
    backup = await _backup(connect(_filled_clock()), kinds=["system"])

    export = backup.to_firmware_zip(system=True, wifi_password=password)

    assert check_firmware_backup(export.data).json("config/wifi.json") == {
        "wifiSsid": "net-a",
        "wifiPass": _MARK,
    }
    assert export.contains_secrets is True
    assert _MARK not in repr(export)


@pytest.mark.parametrize("password", [_MARK, SecretStr(_MARK)])
def test_a_wifi_password_without_system_is_refused(password: str | SecretStr) -> None:
    with pytest.raises(ValueError, match="wifi_password") as caught:
        a_backup(FULL_FILES).to_firmware_zip(wifi_password=password)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_kinds_limit_the_export(connect: Connect) -> None:
    backup = await _backup(connect(_filled_clock()))

    export = backup.to_firmware_zip(kinds=["icons", "scripts"])

    assert list(check_firmware_backup(export.data).entries) == [
        "ICONS/mail.gif",
        "SCRIPTS/clock.ax",
        "SCRIPTS/clock.store.json",
        "SCRIPTS/clock/ding.mp3",
    ]
    assert export.categories == ("icons", "scripts")


async def test_the_export_is_sent_by_maintenance_restore(connect: Connect) -> None:
    clock = _RestoringClock()
    clock.folders = _filled_clock().folders
    clock.scripts = _filled_clock().scripts
    driver = connect(clock)
    backup = await _backup(driver, include_secrets=True)
    export = backup.to_firmware_zip(system=True)

    result = await resolve(driver.client.maintenance.restore(export.data, confirm=True))

    (restored,) = clock.restored
    assert restored.entries == check_firmware_backup(export.data).entries
    assert restored.crc_mismatches == ()
    assert result.ok is True
    assert result.applied.wifi == 1
    assert result.applied.system == 1
    assert result.applied.icons == 1
    assert result.applied.scripts == 1


async def test_both_clients_make_the_same_export() -> None:
    exports = []
    for driver_class in (SyncDriver, AsyncDriver):
        opened = driver_class(_filled_clock(), "clock.invalid")
        try:
            backup = await resolve(opened.client.maintenance.create_backup())
        finally:
            await opened.close()
        exports.append(backup.to_firmware_zip(system=True).data)

    assert exports[0] == exports[1]


# The arguments.


@pytest.mark.parametrize("kinds", ["icons", [], ["icons", _MARK], [1]])
def test_kinds_that_are_not_valid_are_refused(kinds: Any) -> None:
    with pytest.raises(ValueError, match="kinds") as caught:
        a_backup(FULL_FILES).to_firmware_zip(kinds=kinds)

    assert _MARK not in str(caught.value)


@pytest.mark.parametrize("system", [1, "yes", None])
def test_system_must_be_a_bool(system: Any) -> None:
    with pytest.raises(ValueError, match="system"):
        a_backup(FULL_FILES).to_firmware_zip(system=system)


@pytest.mark.parametrize(
    "password", ["", SecretStr(""), _MARK.encode(), 1, [_MARK], SecretStr]
)
def test_a_wifi_password_that_is_not_valid_is_refused(password: Any) -> None:
    with pytest.raises(ValueError, match="wifi_password") as caught:
        a_backup(FULL_FILES).to_firmware_zip(system=True, wifi_password=password)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


def test_the_arguments_are_keywords_only() -> None:
    with pytest.raises(TypeError):
        a_backup().to_firmware_zip(["icons"])  # type: ignore[call-arg]


def test_a_backup_that_cannot_be_sent_is_refused_without_its_content() -> None:
    backup = a_backup({"settings.json": f'{{"{_MARK}":1}}'.encode()})

    with pytest.raises(BackupFormatError) as caught:
        backup.to_firmware_zip()

    assert caught.value.reason == "bad_content"
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


def test_an_empty_backup_is_a_manifest_alone() -> None:
    export = a_backup().to_firmware_zip()

    read = check_firmware_backup(export.data)
    assert read.entries == {}
    assert read.manifest["categories"] == []
    assert export.categories == ()


# The library format stays as it is.


def test_the_library_format_is_unchanged_by_an_export() -> None:
    backup = a_backup(FULL_FILES, contains_secrets=True)
    before = backup.to_bytes()

    backup.to_firmware_zip(system=True)

    assert backup.to_bytes() == before
    assert Backup.from_bytes(before) == backup


@pytest.mark.parametrize(
    ("files", "reason"), [(FULL_FILES, "bad_entry_name"), ({}, "wrong_format")]
)
def test_the_library_refuses_an_export(files: dict[str, bytes], reason: str) -> None:
    export = a_backup(files).to_firmware_zip(system=True)

    with pytest.raises(BackupFormatError) as caught:
        Backup.from_bytes(export.data)

    assert caught.value.reason == reason


# FirmwareExport.


def test_the_repr_shows_no_data() -> None:
    backup = a_backup(
        {
            "system.json": json.dumps(
                {"wifiSsid": _MARK, "wifiPass": _MARK, "hostname": _MARK}
            ).encode(),
            f"ICONS/{_MARK}.gif": GIF,
        }
    )

    export = backup.to_firmware_zip(system=True)

    assert _MARK.encode() in export.data
    for shown in (repr(export), str(export)):
        assert _MARK not in shown
        assert "contains_secrets=True" in shown


@pytest.mark.parametrize(
    "name", ["data", "categories", "warnings", "contains_secrets", "other"]
)
def test_an_export_cannot_be_changed(name: str) -> None:
    export = a_backup().to_firmware_zip()

    with pytest.raises(AttributeError):
        setattr(export, name, b"")


def test_an_export_is_no_dataclass() -> None:
    export = a_backup(FULL_FILES).to_firmware_zip()

    assert not dataclasses.is_dataclass(export)
    with pytest.raises(TypeError):
        dataclasses.replace(export, data=b"")  # type: ignore[type-var]
    with pytest.raises(TypeError):
        dataclasses.asdict(export)  # type: ignore[call-overload]


@pytest.mark.skipif(sys.version_info < (3, 13), reason="copy.replace is new in 3.13")
def test_an_export_cannot_be_replaced_by_copy() -> None:
    export = a_backup(FULL_FILES).to_firmware_zip()

    with pytest.raises(TypeError):
        copy.replace(export, data=b"")  # type: ignore[attr-defined, type-var, arg-type, unused-ignore]


def test_exports_of_the_same_backup_are_equal() -> None:
    backup = a_backup(FULL_FILES)

    assert backup.to_firmware_zip() == backup.to_firmware_zip()
    assert backup.to_firmware_zip() != backup.to_firmware_zip(kinds=["icons"])
    assert backup.to_firmware_zip() != backup


@pytest.mark.parametrize(
    "operation",
    [copy.copy, copy.deepcopy, pickle.dumps],
    ids=["copy", "deepcopy", "pickle"],
)
def test_an_export_cannot_be_pickled_or_copied(operation: Any) -> None:
    export = a_backup(FULL_FILES).to_firmware_zip()

    with pytest.raises(TypeError, match="secrets"):
        operation(export)


def test_an_export_is_saved_as_its_bytes(tmp_path: Path) -> None:
    export = a_backup(FULL_FILES).to_firmware_zip()

    export.save(tmp_path / "backup.zip")

    assert (tmp_path / "backup.zip").read_bytes() == export.data
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["backup.zip"]


@_posix
def test_a_saved_export_has_the_rights_of_its_owner_only(tmp_path: Path) -> None:
    a_backup().to_firmware_zip().save(tmp_path / "backup.zip")

    assert stat.S_IMODE((tmp_path / "backup.zip").stat().st_mode) == 0o600


def test_an_existing_file_is_kept_without_overwrite(tmp_path: Path) -> None:
    target = tmp_path / f"{_MARK}.zip"
    target.write_bytes(b"old")
    export = a_backup().to_firmware_zip()

    with pytest.raises(FileExistsError) as caught:
        export.save(target)

    assert target.read_bytes() == b"old"
    assert _MARK not in f"{caught.value!s} {caught.value!r}"
    export.save(target, overwrite=True)
    assert target.read_bytes() == export.data


@_links
def test_a_link_is_never_followed_or_replaced(tmp_path: Path) -> None:
    real = tmp_path / "real.zip"
    real.write_bytes(b"real")
    (tmp_path / f"{_MARK}.zip").symlink_to(real)
    export = a_backup().to_firmware_zip()

    with pytest.raises(BackupError) as caught:
        export.save(tmp_path / f"{_MARK}.zip", overwrite=True)

    assert real.read_bytes() == b"real"
    assert _MARK not in str(caught.value)


def test_a_missing_folder_raises_without_its_name(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError) as caught:
        a_backup().to_firmware_zip().save(tmp_path / _MARK / "backup.zip")

    assert _MARK not in f"{caught.value!s} {caught.value!r} {caught.value.filename}"


@pytest.mark.parametrize("path", [b"backup.zip", 1, None, ""])
def test_a_path_that_is_not_valid_is_refused(path: Any) -> None:
    with pytest.raises(ValueError, match="path"):
        a_backup().to_firmware_zip().save(path)


def test_overwrite_must_be_a_bool(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="overwrite"):
        a_backup().to_firmware_zip().save(tmp_path / "b.zip", overwrite=1)  # type: ignore[arg-type]
