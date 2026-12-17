"""Tests of the backup of the library against awtrix-linux.

Every test starts containers of its own from the image of the harness, published
on a free port of the loopback address and removed afterwards, and never restores
into the program of ``AWTRIX_LINUX_URL``. A backup is made, the containers are
changed and the backup is restored, and what was read back is compared. The tests
that restore carry the comment ``WRITE``, as a convention of this folder. All
tests need the docker command and the image, and are skipped without them.

Nothing here was seen on a hardware clock.
"""

import io
import zipfile
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Backup,
    BackupFormatError,
    BadRequestError,
    RadioStation,
    SettingsUpdate,
    SystemUpdate,
)
from tests.backups import make_backup
from tests.clients import resolve
from tests.integration.containers import Container, start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_SOURCE = 'function setup() end\nfunction draw() end -- "backup"\n'
_PALETTE = b"FF0000\n00FF00\n"
# Not a real recording: the clock stores the bytes, which is all that is compared.
_MP3 = b"\xff\xfb\x90\x00" + bytes(range(64))
_SECRET = "BACKUPSECRET-4471-kd"
_STATION = RadioStation(name="Kept", url="https://example.invalid/kept")


@contextmanager
def _box(prefix: str) -> Iterator[tuple[Container, str]]:
    with start_container(prefix) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restored into.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def url() -> Iterator[str]:
    with _box("awtrixng-backup-a") as (_, address):
        yield address


@pytest.fixture
def other_url() -> Iterator[str]:
    with _box("awtrixng-backup-b") as (_, address):
        yield address


def _open(kind: str, url: str) -> _Clock:
    return AwtrixClient(url) if kind == "sync" else AsyncAwtrixClient(url)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def clock(kind: str, url: str) -> AsyncIterator[_Clock]:
    opened = _open(kind, url)
    try:
        yield opened
    finally:
        await _close(opened)


@pytest.fixture
async def other(kind: str, other_url: str) -> AsyncIterator[_Clock]:
    opened = _open(kind, other_url)
    try:
        yield opened
    finally:
        await _close(opened)


async def _fill(clock: _Clock) -> None:
    await resolve(clock.settings.update(SettingsUpdate(brightness=33)))
    await resolve(clock.files.upload(_GIF, "/ICONS", "kept.gif"))
    await resolve(clock.files.upload(_PALETTE, "/PALETTES", "kept"))
    # awtrix-linux takes MP3 files although it reports no MP3 in its capabilities,
    # so a restore must not leave them out because of the report.
    await resolve(clock.files.upload(_MP3, "/MP3", "kept.mp3"))
    await resolve(clock.audio.stations.replace([_STATION]))
    await resolve(clock.scripts.install("kept", _SOURCE))
    await resolve(clock.apps.set_order([], ["kept"]))


async def _names(clock: _Clock, folder: str) -> list[str]:
    listed = await resolve(clock.files.list(folder))
    return sorted(file.name for file in listed.files if file.name is not None)


async def _state(clock: _Clock) -> dict[str, object]:
    stations = await resolve(clock.audio.stations.get())
    return {
        "brightness": (await resolve(clock.settings.get())).brightness,
        "icons": await _names(clock, "/ICONS"),
        "palettes": await _names(clock, "/PALETTES"),
        "mp3": await _names(clock, "/MP3"),
        "stations": [(s.name, s.url) for s in stations],
        "source": await resolve(clock.scripts.source("kept")),
    }


async def test_a_backup_is_restored_after_the_clock_was_changed(clock: _Clock) -> None:
    # WRITE: changes and restores a container of its own.
    await _fill(clock)
    before = await _state(clock)
    backup = await resolve(clock.maintenance.create_backup())

    await resolve(clock.settings.update(SettingsUpdate(brightness=77)))
    await resolve(clock.files.delete("/ICONS/kept.gif"))
    await resolve(clock.files.delete("/MP3/kept.mp3"))
    await resolve(clock.scripts.install("kept", "function setup() end\n"))
    assert await _state(clock) != before

    result = await resolve(clock.maintenance.restore_backup(backup, confirm=True))

    assert result.failures == ()
    assert await _state(clock) == before
    assert result.restart_needed is False
    assert "system" not in result.applied


async def test_a_backup_is_restored_into_a_second_clock(
    clock: _Clock, other: _Clock
) -> None:
    # WRITE: restores into a second container of its own.
    await _fill(clock)
    backup = await resolve(clock.maintenance.create_backup())
    path = Backup.from_bytes(backup.to_bytes())

    result = await resolve(other.maintenance.restore_backup(path, confirm=True))

    assert result.failures == ()
    assert await _state(other) == await _state(clock)


async def test_the_default_backup_holds_no_secret(clock: _Clock) -> None:
    # WRITE: sets a password of the broker in a container of its own.
    await resolve(clock.system.update(SystemUpdate(mqtt_pass=_SECRET)))

    backup = await resolve(clock.maintenance.create_backup())

    with zipfile.ZipFile(io.BytesIO(backup.to_bytes())) as archive:
        content = b"".join(archive.read(name) for name in archive.namelist())
    assert _SECRET.encode() not in content
    assert backup.contains_secrets is False

    with_secrets = await resolve(clock.maintenance.create_backup(include_secrets=True))
    assert with_secrets.contains_secrets is True


@pytest.mark.parametrize(
    ("entries", "reason"),
    [([], "wrong_format"), ([("config/settings.json", "{}")], "bad_entry_name")],
)
def test_a_backup_of_the_web_ui_is_refused_by_the_library(
    entries: list[tuple[str, str]], reason: str
) -> None:
    with pytest.raises(BackupFormatError) as caught:
        Backup.from_bytes(make_backup(entries))

    assert caught.value.reason == reason


async def test_a_backup_of_the_library_is_refused_by_the_clock(clock: _Clock) -> None:
    # WRITE: sends a file to a container of its own, which must change nothing.
    await _fill(clock)
    before = await _state(clock)
    backup = await resolve(clock.maintenance.create_backup())

    with pytest.raises(BadRequestError):
        await resolve(clock.maintenance.restore(backup.to_bytes(), confirm=True))

    assert await _state(clock) == before
