"""Tests of ``maintenance.restore`` against awtrix-linux.

A restore overwrites the settings, the system configuration, the login and the
files of the program, and cannot be undone. Nothing is shared with the other
tests of this folder for that reason: each test starts a container of its own
from the image of the harness, published on a free port of the loopback address
and removed afterwards, and never restores into the program of
``AWTRIX_LINUX_URL``. The backups are built by ``tests/backups.py`` and hold
nothing of a real clock. The helpers are in ``containers.py``.

The tests that restore carry the comment ``WRITE``, as a convention of this
folder. All tests need the docker command and the image, and are skipped without
them, or if ``DOCKER_HOST`` names another computer.

Nothing here was seen on a hardware clock.
"""

import json
import logging
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    ConfirmationRequiredError,
    NotPersistedError,
    PayloadTooLargeError,
    RadioStation,
    RestoreRejectedError,
    SettingsUpdate,
)
from tests.backups import make_backup
from tests.clients import resolve
from tests.integration.containers import Container, docker, start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-restore-test"
_MARK = "RESTOREMARK-7142-nb"
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_USER = "restore"
_PASSWORD = "restore-password"
_NEW_USER = "restored"
_NEW_PASSWORD = "restored-password"
_STATION = {"name": "Restored", "url": "https://example.invalid/restored"}


@pytest.fixture
def box() -> Iterator[tuple[Container, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restored into.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def _open(
    kind: str, url: str, username: str | None = None, password: str | None = None
) -> _Clock:
    if kind == "sync":
        return AwtrixClient(url, username=username, password=password)
    return AsyncAwtrixClient(url, username=username, password=password)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def clock(kind: str, box: tuple[Container, str]) -> AsyncIterator[_Clock]:
    _, url = box
    opened = _open(kind, url)
    try:
        yield opened
    finally:
        await _close(opened)


def _enable_login(url: str, user: str = _USER, password: str = _PASSWORD) -> None:
    answer = httpx.put(
        url + "/api/v1/system",
        json={"authEnabled": True, "authUser": user, "authPass": password},
        timeout=5,
    )
    assert answer.status_code == 200


def _status(url: str, path: str, auth: tuple[str, str] | None = None) -> int:
    """Return the status of a GET, without the library."""
    return httpx.get(url + path, auth=auth, timeout=5).status_code


async def _brightness(clock: _Clock) -> int | None:
    return (await resolve(clock.settings.get())).brightness


async def _names(clock: _Clock, folder: str) -> list[str]:
    listed = await resolve(clock.files.list(folder))
    return sorted(file.name for file in listed.files if file.name is not None)


def _full_backup() -> bytes:
    return make_backup(
        [
            ("config/settings.json", json.dumps({"brightness": 55})),
            ("config/system.json", json.dumps({"ntpServer": "ntp.example.invalid"})),
            ("apploop.json", json.dumps({"order": ["Date", "Time"], "disabled": []})),
            ("radio.json", json.dumps({"stations": [_STATION]})),
            ("ICONS/restored.gif", _GIF),
            ("MELODIES/restored", "restored:d=4,o=5,b=100:8c6,8e6"),
            ("PALETTES/restored", "FF0000\n00FF00\n"),
        ]
    )


async def test_a_generated_backup_is_restored_and_read_back(clock: _Clock) -> None:
    # WRITE: restores into a container of its own.
    before = await _brightness(clock)
    assert before != 55

    result = await resolve(clock.maintenance.restore(_full_backup(), confirm=True))

    assert result.ok is True
    assert result.error is None
    applied = result.applied
    assert (applied.settings, applied.system, applied.app_loop) == (1, 1, 1)
    assert (applied.radio_stations, applied.icons) == (1, 1)
    assert (applied.melodies, applied.palettes, applied.skipped) == (1, 1, 0)
    assert result.warnings == []
    assert await _brightness(clock) == 55
    assert (await resolve(clock.system.get())).ntp_server == "ntp.example.invalid"
    stations = await resolve(clock.audio.stations.get())
    assert [(s.name, s.url) for s in stations] == [(_STATION["name"], _STATION["url"])]
    assert await _names(clock, "/ICONS") == ["restored.gif"]
    assert await _names(clock, "/MELODIES") == ["restored"]
    assert await _names(clock, "/PALETTES") == ["restored"]


async def test_a_backup_is_restored_from_a_path(clock: _Clock, tmp_path: Path) -> None:
    # WRITE: restores into a container of its own.
    path = tmp_path / "my-backup.zip"
    path.write_bytes(make_backup([("config/settings.json", '{"brightness": 56}')]))

    result = await resolve(clock.maintenance.restore(path, confirm=True))
    again = await resolve(clock.maintenance.restore(str(path), confirm=True))

    assert result.applied.settings == again.applied.settings == 1
    assert await _brightness(clock) == 56


async def test_a_second_restore_of_the_same_backup_is_the_same(
    clock: _Clock,
) -> None:
    # WRITE: restores twice into a container of its own.
    first = await resolve(clock.maintenance.restore(_full_backup(), confirm=True))
    second = await resolve(clock.maintenance.restore(_full_backup(), confirm=True))

    assert first.applied == second.applied
    assert second.warnings == []
    assert await _names(clock, "/ICONS") == ["restored.gif"]


async def test_entries_that_the_clock_skips_are_counted_and_not_an_error(
    clock: _Clock, caplog: pytest.LogCaptureFixture
) -> None:
    # WRITE: restores into a container of its own.
    await resolve(clock.files.upload(_GIF, "/ICONS", "kept.gif"))
    backup = make_backup(
        [
            (f"zz/{_MARK}.bin", "data"),
            ("ICONS/bad.png", "not an image"),
            ("ICONS/kept.gif", "not an image"),
            ("config/settings.json", json.dumps({"brightness": 57})),
        ]
    )

    with caplog.at_level(logging.DEBUG):
        result = await resolve(clock.maintenance.restore(backup, confirm=True))

    assert result.ok is True
    assert result.applied.skipped == 3
    assert result.applied.settings == 1
    assert len(result.warnings) == 3
    assert await _names(clock, "/ICONS") == ["kept.gif"]
    assert await _brightness(clock) == 57
    # An entry name is private: no warning is shown or logged.
    for shown in (caplog.text, repr(result), str(result)):
        assert _MARK not in shown


async def test_a_restore_without_confirmation_changes_nothing(clock: _Clock) -> None:
    # WRITE: could restore into a container of its own, and must not.
    before = await _brightness(clock)

    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.restore(_full_backup()))
    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.restore(_full_backup(), confirm=1))  # type: ignore[arg-type]

    assert await _brightness(clock) == before
    assert await _names(clock, "/ICONS") == []


@pytest.mark.parametrize(
    ("name", "backup"),
    [
        ("no zip", b"this is not a zip file " + _MARK.encode()),
        ("no manifest", make_backup([("ICONS/a.gif", _GIF)], manifest=None)),
        (
            "manifest not first",
            make_backup([("ICONS/a.gif", _GIF)], manifest_first=False),
        ),
        (
            "another app",
            make_backup(
                [("ICONS/a.gif", _GIF)], manifest={"app": _MARK, "backupFormat": 1}
            ),
        ),
        (
            "newer format",
            make_backup(
                [("ICONS/a.gif", _GIF)],
                manifest={"app": "awtrix-ng", "backupFormat": 2},
            ),
        ),
        ("empty", b""),
    ],
)
async def test_a_backup_that_is_rejected_raises_and_changes_nothing(
    clock: _Clock, name: str, backup: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    # WRITE: restores into a container of its own, and expects a rejection.
    with caplog.at_level(logging.DEBUG), pytest.raises(RestoreRejectedError) as caught:
        await resolve(clock.maintenance.restore(backup, confirm=True))

    error = caught.value
    assert isinstance(error, BadRequestError)
    assert error.status == 400
    assert error.result.ok is False
    assert error.result.error
    assert error.message == error.result.error
    assert error.result.applied.icons in (0, None)
    assert error.result.applied.settings in (0, None)
    assert await _names(clock, "/ICONS") == []
    for shown in (caplog.text, str(error), repr(error), repr(error.result)):
        assert _MARK not in shown


async def test_entries_before_a_rejection_stay_applied(clock: _Clock) -> None:
    # WRITE: restores into a container of its own, and expects a rejection.
    backup = make_backup(
        [
            ("config/settings.json", json.dumps({"brightness": 58})),
            ("ICONS/early.gif", _GIF),
            ("ICONS/late.gif", _GIF),
        ],
        compressed=["ICONS/late.gif"],
    )

    with pytest.raises(RestoreRejectedError) as caught:
        await resolve(clock.maintenance.restore(backup, confirm=True))

    assert caught.value.result.applied.settings == 1
    assert caught.value.result.applied.icons == 1
    # No roll back: what came before the rejected entry is applied.
    assert await _brightness(clock) == 58
    assert await _names(clock, "/ICONS") == ["early.gif"]


async def test_a_wrong_login_raises_and_restores_nothing(
    kind: str, box: tuple[Container, str]
) -> None:
    # WRITE: could restore into a container of its own, and must not.
    _, url = box
    _enable_login(url)
    wrong = _open(kind, url, username=_USER, password="wrong")
    try:
        with pytest.raises(AuthenticationError):
            await resolve(wrong.maintenance.restore(_full_backup(), confirm=True))
    finally:
        await _close(wrong)

    right = _open(kind, url, username=_USER, password=_PASSWORD)
    try:
        assert await _brightness(right) != 55
        assert await _names(right, "/ICONS") == []
    finally:
        await _close(right)


async def test_a_restored_login_replaces_the_one_of_the_client(
    kind: str, box: tuple[Container, str]
) -> None:
    # WRITE: restores a new login into a container of its own.
    _, url = box
    _enable_login(url)
    backup = make_backup(
        [
            (
                "config/system.json",
                json.dumps(
                    {
                        "authEnabled": True,
                        "authUser": _NEW_USER,
                        "authPass": _NEW_PASSWORD,
                    }
                ),
            )
        ]
    )
    old = _open(kind, url, username=_USER, password=_PASSWORD)
    try:
        result = await resolve(old.maintenance.restore(backup, confirm=True))
        assert result.applied.system == 1
        # The library does not change the login of the client.
        with pytest.raises(AuthenticationError):
            await _brightness(old)
    finally:
        await _close(old)

    new = _open(kind, url, username=_NEW_USER, password=_NEW_PASSWORD)
    try:
        assert await _brightness(new) is not None
    finally:
        await _close(new)
    assert _status(url, "/api/v1/settings") == 401
    assert _status(url, "/api/v1/settings", (_USER, _PASSWORD)) == 401


async def test_the_capabilities_are_read_again_after_a_restore(
    clock: _Clock, caplog: pytest.LogCaptureFixture
) -> None:
    # WRITE: restores into a container of its own.
    def reads() -> int:
        return sum(
            "/api/v1/capabilities answered" in record.getMessage()
            for record in caplog.records
        )

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        await resolve(clock.device.capabilities())
        await resolve(clock.device.capabilities())
        assert reads() == 1

        await resolve(clock.maintenance.restore(_full_backup(), confirm=True))
        capabilities = await resolve(clock.device.capabilities())

        assert reads() == 2
    assert capabilities.platform.id == "linux"


async def test_a_backup_that_is_too_large_raises(clock: _Clock) -> None:
    # WRITE: could restore into a container of its own, and is refused by it.
    backup = make_backup([("zz/pad.bin", b"\x00" * (9 * 1024 * 1024))])

    with pytest.raises(PayloadTooLargeError):
        await resolve(clock.maintenance.restore(backup, confirm=True))

    assert await _brightness(clock) is not None


async def test_a_restore_that_could_not_be_saved_is_not_persisted(
    clock: _Clock, box: tuple[Container, str]
) -> None:
    # WRITE: restores into a container of its own, whose data folder is read only.
    started, _ = box
    docker("exec", started.name, "chmod", "555", "/data")
    backup = make_backup([("config/settings.json", json.dumps({"brightness": 59}))])

    with pytest.raises(NotPersistedError):
        await resolve(clock.maintenance.restore(backup, confirm=True))

    # The restore is active, and lost with a restart of the program.
    assert await _brightness(clock) == 59


async def test_settings_that_the_client_sets_are_overwritten(clock: _Clock) -> None:
    # WRITE: changes and restores a container of its own.
    await resolve(clock.settings.update(SettingsUpdate(brightness=33)))
    await resolve(
        clock.audio.stations.replace(
            [RadioStation(name="Old", url="https://example.invalid/o")]
        )
    )

    await resolve(clock.maintenance.restore(_full_backup(), confirm=True))

    assert await _brightness(clock) == 55
    stations = await resolve(clock.audio.stations.get())
    assert [s.name for s in stations] == [_STATION["name"]]
