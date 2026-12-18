"""Tests of the export of a library backup to the format of the clock, on awtrix-linux.

A backup of the library is made, exported with ``Backup.to_firmware_zip``, sent
with ``maintenance.restore`` and read back after a restart. Every test starts
containers of its own from the image of the harness, with the restart policy
``unless-stopped``, published on a fixed port of the loopback address so that
the address stays the same after a restart, and never restores into the program
of ``AWTRIX_LINUX_URL``. The tests that restore carry the comment ``WRITE``, as
a convention of this folder. All tests need the docker command and the image,
and are skipped without them.

Nothing here was seen on a hardware clock.
"""

import hashlib
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    BackupFormatError,
    ForbiddenError,
    RadioStation,
    SettingsUpdate,
    SystemUpdate,
)
from tests.clients import resolve
from tests.firmware_zip import check_firmware_backup
from tests.integration.containers import (
    FixedPortContainer,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_PALETTE = b"FF0000\n00FF00\n"
# An MP3 and a melody never share a name on the clock.
_MELODY = b"tune:d=4,o=5,b=100:e,c"
# Not a real recording: the clock stores the bytes, which is all that is compared.
_MP3 = b"\xff\xfb\x90\x00" + bytes(range(64))
# A script with two settings, which never writes its store itself.
_SOURCE = (
    '# @config who   text   "Your name" default="World" maxlen=8\n'
    '# @config every number "Refresh"   default=15 min=1 max=60 unit=min\n'
    "class Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
)
_STATION = RadioStation(name="Kept", url="https://example.invalid/kept")
_HUB = "https://hub.example.invalid/icons/"


@contextmanager
def _box(prefix: str) -> Iterator[tuple[FixedPortContainer, str]]:
    with start_container_on_fixed_port(prefix) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restored into.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def source_box() -> Iterator[tuple[FixedPortContainer, str]]:
    with _box("awtrixng-export-a") as box:
        yield box


@pytest.fixture
def target_box() -> Iterator[tuple[FixedPortContainer, str]]:
    with _box("awtrixng-export-b") as box:
        yield box


def _open(kind: str, url: str) -> _Clock:
    return AwtrixClient(url) if kind == "sync" else AsyncAwtrixClient(url)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def source(
    kind: str, source_box: tuple[FixedPortContainer, str]
) -> AsyncIterator[_Clock]:
    opened = _open(kind, source_box[1])
    try:
        yield opened
    finally:
        await _close(opened)


@pytest.fixture
async def target(
    kind: str, target_box: tuple[FixedPortContainer, str]
) -> AsyncIterator[_Clock]:
    opened = _open(kind, target_box[1])
    try:
        yield opened
    finally:
        await _close(opened)


async def _fill(clock: _Clock) -> None:
    await resolve(clock.settings.update(SettingsUpdate(brightness=33)))
    await resolve(clock.system.update(SystemUpdate(hostname="exported-a")))
    await resolve(clock.files.upload(_GIF, "/ICONS", "kept.gif"))
    await resolve(
        clock.icons.set_origin(
            "kept.gif", _HUB, "kept", hashlib.sha256(_GIF).hexdigest()
        )
    )
    await resolve(clock.files.upload(_MELODY, "/MELODIES", "tune.txt"))
    await resolve(clock.files.upload(_PALETTE, "/PALETTES", "kept"))
    await resolve(clock.files.upload(_MP3, "/MP3", "kept.mp3"))
    await resolve(clock.audio.stations.replace([_STATION]))
    await resolve(clock.scripts.install("kept", _SOURCE))
    await resolve(clock.scripts.update_config("kept", {"who": "Ada", "every": 30}))
    await resolve(clock.scripts.update_data("kept", {"best": 7}))
    await resolve(clock.apps.set_order([], ["kept"]))


async def _names(clock: _Clock, folder: str) -> list[str]:
    listed = await resolve(clock.files.list(folder))
    return sorted(file.name for file in listed.files if file.name is not None)


async def _state(clock: _Clock) -> dict[str, object]:
    stations = await resolve(clock.audio.stations.get())
    config = await resolve(clock.scripts.config("kept"))
    apps = await resolve(clock.apps.list())
    origins = await resolve(clock.icons.origins())
    return {
        "brightness": (await resolve(clock.settings.get())).brightness,
        "hostname": (await resolve(clock.system.get())).hostname,
        "icons": await _names(clock, "/ICONS"),
        "origins": sorted((o.name, o.hub, o.slug, o.sha256) for o in origins),
        "melodies": await _names(clock, "/MELODIES"),
        "palettes": await _names(clock, "/PALETTES"),
        "mp3": await _names(clock, "/MP3"),
        "stations": [(s.name, s.url) for s in stations],
        "source": await resolve(clock.scripts.source("kept")),
        "config": {field.key: field.value for field in config.fields},
        "data": await resolve(clock.scripts.data("kept")),
        # The apps of the arrangement, in its order, with their slots.
        "app_order": [(app.name, app.slot) for app in apps if app.slot is not None],
    }


async def _reboot(clock: _Clock, container: FixedPortContainer) -> None:
    restarts_before = container.restarts()
    await resolve(clock.device.reboot())
    container.wait_for_restart(restarts_before)


async def test_a_full_export_is_restored_by_the_clock_itself(
    source: _Clock,
    target: _Clock,
    target_box: tuple[FixedPortContainer, str],
) -> None:
    # WRITE: fills one container of its own and restores into a second one.
    await _fill(source)
    backup = await resolve(source.maintenance.create_backup(include_secrets=True))
    export = backup.to_firmware_zip(system=True)
    check_firmware_backup(export.data)

    result = await resolve(target.maintenance.restore(export.data, confirm=True))
    # The script store is written by the script while it runs, so the clock is
    # restarted at once, as the docs recommend.
    await _reboot(target, target_box[0])

    assert result.ok is True
    assert result.applied.skipped == 0
    assert await _state(target) == await _state(source)


async def test_the_settings_and_data_of_a_script_come_back(
    source: _Clock,
    target: _Clock,
    target_box: tuple[FixedPortContainer, str],
) -> None:
    # WRITE: fills one container of its own and restores into a second one.
    await _fill(source)
    backup = await resolve(source.maintenance.create_backup(kinds=["scripts"]))
    export = backup.to_firmware_zip()
    assert check_firmware_backup(export.data).json("SCRIPTS/kept.store.json") == {
        "best": 7,
        "who": "Ada",
        "every": 30,
    }

    await resolve(target.maintenance.restore(export.data, confirm=True))
    await _reboot(target, target_box[0])

    config = await resolve(target.scripts.config("kept"))
    assert {field.key: field.value for field in config.fields} == {
        "who": "Ada",
        "every": 30,
    }
    assert await resolve(target.scripts.data("kept")) == {"best": 7}


async def test_a_clock_in_setup_mode_takes_the_export(
    kind: str, source: _Clock, source_box: tuple[FixedPortContainer, str]
) -> None:
    # WRITE: resets a container of its own and restores into it.
    # Meant for a hardware clock: awtrix-linux has no setup mode, so the test
    # skips there after the reset.
    container, url = source_box
    await _fill(source)
    backup = await resolve(source.maintenance.create_backup(include_secrets=True))
    export = backup.to_firmware_zip(system=True)
    restarts_before = container.restarts()
    await resolve(source.maintenance.factory_reset(confirm=True))
    container.wait_for_restart(restarts_before)

    reset = _open(kind, url)
    try:
        brightness = (await resolve(reset.settings.get())).brightness
        # A clock in setup mode refuses every write but a restore. The value is
        # the one that the clock has, so a clock that takes it is not changed.
        try:
            await resolve(reset.settings.update(SettingsUpdate(brightness=brightness)))
        except ForbiddenError:
            pass
        else:
            pytest.skip("the container is not in setup mode after a factory reset")
        result = await resolve(reset.maintenance.restore(export.data, confirm=True))
        assert result.ok is True
        assert result.applied.wifi == int("wifi" in export.categories)
    finally:
        await _close(reset)


async def test_a_backup_without_secrets_leaves_the_wifi_as_it_is(
    target: _Clock,
    target_box: tuple[FixedPortContainer, str],
) -> None:
    # WRITE: restores into a container of its own.
    before = (await resolve(target.system.get())).wifi_ssid
    backup = await resolve(target.maintenance.create_backup(kinds=["system"]))
    export = backup.to_firmware_zip(system=True)

    assert "config/wifi.json" not in check_firmware_backup(export.data).entries
    result = await resolve(target.maintenance.restore(export.data, confirm=True))
    # The network name is read after a restart, from what the clock stored.
    await _reboot(target, target_box[0])

    assert result.applied.wifi == 0
    assert (await resolve(target.system.get())).wifi_ssid == before


async def test_an_export_is_refused_by_restore_backup(target: _Clock) -> None:
    # WRITE: could restore into a container of its own, and must not.
    await resolve(target.settings.update(SettingsUpdate(brightness=33)))
    backup = await resolve(target.maintenance.create_backup())
    await resolve(target.settings.update(SettingsUpdate(brightness=44)))

    with pytest.raises(BackupFormatError):
        await resolve(
            target.maintenance.restore_backup(
                backup.to_firmware_zip().data, confirm=True
            )
        )

    assert (await resolve(target.settings.get())).brightness == 44
