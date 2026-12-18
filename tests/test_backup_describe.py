"""Tests of ``Backup.describe`` and of the dry run of ``maintenance.restore_backup``."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

from awtrixng import (
    Backup,
    BackupDescription,
    BackupError,
    BackupFormatError,
    BackupRestoreResult,
    BackupSkipped,
    BackupWarning,
    ConfirmationRequiredError,
)
from tests.backup_archives import CREATED, FULL_FILES, a_backup, a_full_backup
from tests.backup_clock import BackupClock
from tests.clients import AsyncDriver, Connect, Driver, SyncDriver, resolve
from tests.windows_open import refuse_folders_as_on_windows

_MARK = "DESCRIBEMARK-7702-ob"


async def _restore(clock: Driver, backup: Any, **options: Any) -> BackupRestoreResult:
    return await resolve(clock.client.maintenance.restore_backup(backup, **options))


def test_the_description_counts_the_items_and_holds_no_content() -> None:
    backup = a_full_backup(
        contains_secrets=True,
        skipped=[BackupSkipped(kind="mp3", reason="unsupported")],
        warnings=[BackupWarning(kind="icons", code="file_vanished", count=2)],
    )

    description = backup.describe()

    assert description.counts == {
        "settings": 1,
        "system": 1,
        "app_order": 1,
        "radio_stations": 1,
        "icon_origins": 1,
        "icons": 2,
        "melodies": 1,
        "palettes": 1,
        "mp3": 1,
        "scripts": 2,
    }
    assert description.format_version == 1
    assert description.created_at == CREATED
    assert description.platform == "linux"
    assert description.firmware_version == "1.3.0"
    assert description.library_version == "0.7.0"
    assert description.contains_secrets is True
    assert description.size_bytes == sum(len(c) for c in FULL_FILES.values())
    assert description.skipped == backup.skipped
    assert description.warnings == backup.warnings


def test_the_description_never_shows_a_name_or_a_value() -> None:
    files = {
        f"ICONS/{_MARK}.gif": b"GIF89a",
        "system.json": f'{{"wifiPass":"{_MARK}"}}'.encode(),
        f"scripts/{_MARK}/source.ax": f"return nil # {_MARK}".encode(),
    }
    description = a_backup(files).describe()

    for text in (
        repr(description),
        str(description),
        description.model_dump_json(),
        repr(description.model_dump()),
    ):
        assert _MARK not in text


def test_the_count_of_a_list_that_cannot_be_read_is_one() -> None:
    files = {
        "radio.json": b"not json",
        "icon-origins.json": b"[]",
    }
    description = a_backup(files).describe()

    assert description.counts == {"radio_stations": 1, "icon_origins": 1}


def test_an_empty_backup_has_an_empty_description() -> None:
    description = a_backup().describe()

    assert description.counts == {}
    assert description.size_bytes == 0


def test_a_description_is_frozen_and_strict() -> None:
    description = a_backup().describe()

    with pytest.raises(ValidationError):
        description.platform = "x"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        BackupDescription.model_validate({**description.model_dump(), "extra": 1})


async def test_a_dry_run_sends_no_request_at_all(connect: Connect) -> None:
    clock = BackupClock()
    result = await _restore(connect(clock), a_full_backup(), dry_run=True, system=True)

    assert clock.requests == []
    assert result.dry_run is True
    assert result.applied == a_full_backup().describe().counts
    assert result.failures == ()
    assert result.skipped == ()
    assert result.login_changed is False
    assert result.wifi_changed is False
    assert result.restart_needed is False


async def test_a_dry_run_needs_no_confirmation(connect: Connect) -> None:
    clock = BackupClock()
    result = await _restore(connect(clock), a_full_backup(), dry_run=True)

    assert result.dry_run is True


async def test_the_system_configuration_is_left_out_without_the_option(
    connect: Connect,
) -> None:
    clock = BackupClock()
    result = await _restore(connect(clock), a_full_backup(), dry_run=True)

    assert "system" not in result.applied
    assert [(n.kind, n.reason) for n in result.skipped] == [("system", "not_requested")]
    assert result.applied["settings"] == 1


async def test_the_kinds_limit_what_would_be_sent(connect: Connect) -> None:
    clock = BackupClock()
    result = await _restore(
        connect(clock),
        a_full_backup(),
        dry_run=True,
        kinds=["icons", "scripts", "radio_stations"],
    )

    assert result.applied == {"icons": 2, "scripts": 2, "radio_stations": 1}
    assert result.skipped == ()


async def test_a_kind_that_is_asked_for_and_not_held_is_skipped(
    connect: Connect,
) -> None:
    clock = BackupClock()
    result = await _restore(
        connect(clock),
        a_backup({"settings.json": b'{"brightness":5}'}),
        dry_run=True,
        kinds=["settings", "mp3"],
    )

    assert result.applied == {"settings": 1}
    assert [(n.kind, n.reason) for n in result.skipped] == [("mp3", "not_in_backup")]


async def test_the_source_can_be_a_path_or_bytes(
    connect: Connect, tmp_path: Any
) -> None:
    backup = a_full_backup()
    backup.save(tmp_path / "backup.zip")
    clock = BackupClock()
    driver = connect(clock)

    by_backup = await _restore(driver, backup, dry_run=True)
    by_path = await _restore(driver, tmp_path / "backup.zip", dry_run=True)
    by_text = await _restore(driver, str(tmp_path / "backup.zip"), dry_run=True)
    by_bytes = await _restore(driver, backup.to_bytes(), dry_run=True)
    by_view = await _restore(driver, memoryview(backup.to_bytes()), dry_run=True)
    by_array = await _restore(driver, bytearray(backup.to_bytes()), dry_run=True)

    assert by_backup == by_path == by_text == by_bytes == by_view == by_array
    assert clock.requests == []


@pytest.mark.parametrize("like_windows", [False, True])
@pytest.mark.parametrize("as_text", [False, True])
async def test_a_folder_is_refused_before_anything_is_sent(
    connect: Connect,
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
    as_text: bool,
    like_windows: bool,
) -> None:
    folder = tmp_path / _MARK
    folder.mkdir()
    clock = BackupClock()
    if like_windows:
        refuse_folders_as_on_windows(monkeypatch)

    with pytest.raises(IsADirectoryError) as caught:
        await _restore(connect(clock), str(folder) if as_text else folder, confirm=True)

    assert _MARK not in f"{caught.value!s} {caught.value!r} {caught.value.args!r}"
    assert caught.value.filename is None
    assert clock.requests == []


@pytest.mark.parametrize("source", [5, None, ["a"], {"a": 1}, 1.5])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    with pytest.raises(ValueError, match="backup must be"):
        await _restore(connect(BackupClock()), source, dry_run=True)


async def test_bytes_that_are_no_backup_are_refused(connect: Connect) -> None:
    with pytest.raises(BackupFormatError):
        await _restore(connect(BackupClock()), b"PK not a backup", dry_run=True)


async def test_the_web_ui_file_is_refused(connect: Connect) -> None:
    from tests.backups import make_backup

    with pytest.raises(BackupFormatError) as caught:
        await _restore(connect(BackupClock()), make_backup(), dry_run=True)

    assert caught.value.reason == "wrong_format"


@pytest.mark.parametrize("confirm", [False, 1, "yes", None])
async def test_a_restore_that_sends_needs_the_confirmation(
    connect: Connect, confirm: Any, tmp_path: Any
) -> None:
    clock = BackupClock()
    missing = tmp_path / "missing.zip"

    with pytest.raises(ConfirmationRequiredError):
        await _restore(connect(clock), missing, confirm=confirm)

    assert clock.requests == []


@pytest.mark.parametrize("name", ["system", "dry_run"])
@pytest.mark.parametrize("value", [1, None, "yes"])
async def test_flags_must_be_bool(connect: Connect, name: str, value: Any) -> None:
    clock = BackupClock()

    with pytest.raises(ValueError, match="bool"):
        await _restore(connect(clock), a_backup(), **{name: value})

    assert clock.requests == []


@pytest.mark.parametrize("kinds", ["icons", [], ["other"], [5]])
async def test_kinds_that_are_not_valid_are_refused(
    connect: Connect, kinds: Any
) -> None:
    with pytest.raises(ValueError, match="kinds"):
        await _restore(connect(BackupClock()), a_backup(), dry_run=True, kinds=kinds)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("settings.json", b"not json"),
        ("settings.json", b'{"brightness":"high"}'),
        ("settings.json", b'{"unknownKey":1}'),
        ("settings.json", b"{}"),
        ("system.json", b'{"wifiPass":5}'),
        ("system.json", b"[]"),
        ("system.json", b"{}"),
        ("apploop.json", b'{"order":["next"],"disabled":[]}'),
        ("apploop.json", b'{"order":[],"disabled":"Date"}'),
        ("apploop.json", b"[]"),
        ("apploop.json", b'{"order":[]}'),
        ("radio.json", b'{"stations":[{"name":"A"}]}'),
        ("radio.json", b'{"stations":[{"name":"A\\n","url":"u"}]}'),
        ("radio.json", b'{"stations":"x"}'),
        ("radio.json", b"[]"),
        ("icon-origins.json", b'[{"name":"a.gif"}]'),
        ("icon-origins.json", b'[{"name":1,"hub":"h","slug":"s","sha256":"x"}]'),
        ("icon-origins.json", b"{}"),
        ("scripts/clock/source.ax", b"\xff\xfe"),
        ("scripts/clock/config.json", b"{}"),
        ("scripts/clock/config.json", b'{"who":[1]}'),
        ("scripts/clock/config.json", b'{"bad key":1}'),
        ("scripts/clock/data.json", b"{}"),
        ("scripts/clock/data.json", b"[]"),
        ("scripts/clock/data.json", b'{"a":"\\u0000"}'),
    ],
)
async def test_an_entry_that_cannot_be_sent_is_refused_before_any_request(
    connect: Connect, name: str, content: bytes
) -> None:
    clock = BackupClock()
    backup = a_backup({"ICONS/a.gif": b"GIF89a", name: content})

    with pytest.raises(BackupFormatError) as caught:
        await _restore(connect(clock), backup, dry_run=True, system=True)

    assert caught.value.reason == "bad_content"
    assert clock.requests == []


async def test_an_entry_of_a_kind_that_is_not_asked_for_is_not_checked(
    connect: Connect,
) -> None:
    backup = a_backup({"radio.json": b"not json", "ICONS/a.gif": b"GIF89a"})

    result = await _restore(
        connect(BackupClock()), backup, dry_run=True, kinds=["icons"]
    )

    assert result.applied == {"icons": 1}


async def test_the_system_entry_is_not_checked_without_the_option(
    connect: Connect,
) -> None:
    backup = a_backup({"system.json": b"not json"})

    result = await _restore(connect(BackupClock()), backup, dry_run=True)

    assert result.applied == {}


async def test_both_clients_give_the_same_result() -> None:
    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        driver = driver_class(BackupClock(), "clock.invalid")
        try:
            results.append(await _restore(driver, a_full_backup(), dry_run=True))
        finally:
            await driver.close()

    assert results[0] == results[1]


async def test_a_result_shows_no_name(connect: Connect) -> None:
    backup = a_backup(
        {f"ICONS/{_MARK}.gif": b"GIF89a", "settings.json": b'{"brightness":5}'}
    )
    result = await _restore(connect(BackupClock()), backup, dry_run=True)

    assert _MARK not in repr(result)
    assert _MARK not in result.model_dump_json()


def test_the_names_are_exported() -> None:
    import awtrixng

    for name in (
        "BackupDescription",
        "BackupFailure",
        "BackupRestoreResult",
    ):
        assert name in awtrixng.__all__
    assert issubclass(BackupFormatError, BackupError)
    assert json.loads(a_backup().describe().model_dump_json())["counts"] == {}
    assert Backup is awtrixng.Backup
