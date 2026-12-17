"""Tests of ``maintenance.create_backup`` on both clients, with a made-up clock."""

import ast
import logging
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    AsyncMaintenanceResource,
    AuthenticationError,
    Backup,
    ConnectionFailed,
    MaintenanceResource,
    NotFoundError,
    RequestTimeout,
)
from awtrixng._requests.base import encode_json
from awtrixng._requests.settings import update_settings
from awtrixng.models.settings import Settings
from tests.answers import SETTINGS_LINUX
from tests.backup_clock import BackupClock, reply
from tests.clients import Connect, Driver, resolve

_NOW = datetime(2026, 12, 17, 9, 30, 15, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("awtrixng._backup_collect._now", lambda: _NOW)


async def _create(clock: Driver, **options: Any) -> Backup:
    return await resolve(clock.client.maintenance.create_backup(**options))


def _settings_body(answer: dict[str, Any]) -> bytes:
    update = Settings.model_validate(answer).to_update()
    return encode_json(update_settings(update).json_body)


async def test_the_settings_are_read_in_the_form_that_the_clock_takes_back(
    connect: Connect,
) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=["settings"])

    assert Backup.from_bytes(backup.to_bytes()) == backup
    assert backup.platform == "linux"
    assert backup.firmware_version == "1.3.0"
    assert backup.library_version == awtrixng.__version__
    assert backup.created_at == _NOW
    assert backup.contains_secrets is False
    assert backup.skipped == ()
    assert backup.warnings == ()
    assert list(backup._files) == ["settings.json"]
    assert backup._files["settings.json"] == _settings_body(SETTINGS_LINUX)


async def test_a_backup_only_reads_and_asks_in_order(connect: Connect) -> None:
    clock = BackupClock()
    await _create(connect(clock), kinds=["settings"])

    assert clock.keys == [
        "GET /api/v1/capabilities",
        "GET /api/v1/version",
        "GET /api/v1/settings",
    ]
    assert {request.method for request in clock.requests} == {"GET"}
    assert clock.unrouted == []


async def test_both_clients_make_the_same_backup() -> None:
    from tests.clients import AsyncDriver, SyncDriver

    results = []
    for driver_class in (SyncDriver, AsyncDriver):
        clock = BackupClock()
        driver = driver_class(clock, "clock.invalid")
        try:
            results.append((await _create(driver, kinds=["settings"])).to_bytes())
        finally:
            await driver.close()

    assert results[0] == results[1]


async def test_without_kinds_every_kind_that_exists_is_read(connect: Connect) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock))

    assert "settings.json" in backup._files


@pytest.mark.parametrize(
    "kinds",
    [
        "settings",
        b"settings",
        [],
        (),
        set(),
        ["other"],
        ["settings", "other"],
        [5],
        [None],
        ["Settings"],
        5,
        ["settings", ["scripts"]],
    ],
)
async def test_kinds_that_are_not_valid_are_refused_before_anything_is_sent(
    connect: Connect, kinds: Any
) -> None:
    clock = BackupClock()
    driver = connect(clock)

    with pytest.raises(ValueError, match="kinds") as caught:
        await _create(driver, kinds=kinds)

    assert clock.requests == []
    assert "other" not in str(caught.value)


@pytest.mark.parametrize("kinds", [["settings"], ("settings",), {"settings"}])
async def test_kinds_of_any_collection_are_taken(connect: Connect, kinds: Any) -> None:
    clock = BackupClock()
    backup = await _create(connect(clock), kinds=kinds)

    assert list(backup._files) == ["settings.json"]


@pytest.mark.parametrize("value", [1, 0, None, "yes"])
async def test_include_secrets_must_be_a_bool(connect: Connect, value: Any) -> None:
    clock = BackupClock()

    with pytest.raises(ValueError, match="include_secrets"):
        await _create(connect(clock), include_secrets=value)

    assert clock.requests == []


async def test_settings_that_the_library_cannot_send_again_are_skipped(
    connect: Connect,
) -> None:
    broken = {**SETTINGS_LINUX, "brightness": None}
    clock = BackupClock({"GET /api/v1/settings": reply(200, broken)})
    backup = await _create(connect(clock), kinds=["settings"])

    assert backup._files == {}
    assert [(note.kind, note.reason) for note in backup.skipped] == [
        ("settings", "unreadable")
    ]


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [(401, "unauthorized", AuthenticationError), (404, "notFound", NotFoundError)],
)
async def test_an_error_of_the_clock_is_raised_and_no_backup_is_returned(
    connect: Connect, status: int, code: str, error: type[Exception]
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        return reply(status, {"error": {"code": code, "message": "no"}})

    clock = BackupClock({"GET /api/v1/settings": refuse})

    with pytest.raises(error):
        await _create(connect(clock), kinds=["settings"])


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadTimeout, RequestTimeout),
    ],
)
async def test_a_lost_connection_is_raised(
    connect: Connect, failure: type[httpx.RequestError], error: type[Exception]
) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise failure("failed", request=request)

    clock = BackupClock({"GET /api/v1/settings": broken})

    with pytest.raises(error):
        await _create(connect(clock), kinds=["settings"])


async def test_nothing_of_the_clock_is_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = BackupClock()
    with caplog.at_level(logging.DEBUG):
        backup = await _create(connect(clock), kinds=["settings"])

    assert b"#33CC99" in backup._files["settings.json"]
    assert caplog.records
    for record in caplog.records:
        assert "33CC99" not in repr(record.__dict__)
        assert "Zoom" not in repr(record.__dict__)


def test_both_resources_have_the_method() -> None:
    for resource in (MaintenanceResource, AsyncMaintenanceResource):
        assert hasattr(resource, "create_backup")


def test_no_hardware_test_makes_or_restores_a_backup() -> None:
    names = {"create_backup", "restore_backup"}
    folder = Path(__file__).parent / "hardware"
    found: list[str] = []
    for path in sorted(folder.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute | ast.Name):
                name = node.attr if isinstance(node, ast.Attribute) else node.id
                if name in names:
                    found.append(path.name)

    assert found == []


async def test_a_firmware_version_that_is_no_printable_text_is_made_fit(
    connect: Connect,
) -> None:
    clock = BackupClock(
        {"GET /api/v1/version": reply(200, {"version": "1.3\x00é" + "x" * 80})}
    )

    backup = await _create(connect(clock), kinds=["settings"])

    assert backup.firmware_version == "1.3??" + "x" * 59
    assert Backup.from_bytes(backup.to_bytes()) == backup


async def test_the_version_of_the_library_is_unknown_if_it_is_not_installed(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr("awtrixng._backup_collect._library_version", missing)
    backup = await _create(connect(BackupClock()), kinds=["settings"])

    assert backup.library_version == "unknown"
