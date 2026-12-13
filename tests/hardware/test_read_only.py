"""Tests that only read from a real clock.

They run with ``--hardware``, once for each clock that is configured, and
change nothing.

The expectations (the sizes of 32 by 8 and 52 by 16, the platform ids, the three
indicators, the lists that are not empty) were verified on the owner's TC001 and
TC002 on 2026-12-07, and those of the app list on 2026-12-09, according to the
owner; run details are not recorded. The tests of the settings of the Time app
and of the settings of the clock passed on both clocks on 2026-12-09, according
to the owner. A first failure on another clock may be a
wrong expectation and not a bug of the library, so look at what the clock answers
before you change the library.
"""

import pytest

from awtrixng import AppInfo, AudioState, Color, RadioStation
from tests.clients import resolve
from tests.hardware.config import DeviceSpec
from tests.hardware.conftest import Clock
from tests.hardware.guard import MINIMUM_VERSION, parse_version
from tests.unknown_fields import unknown_fields


async def test_the_state_is_read(clock: Clock) -> None:
    state = await resolve(clock.device.state())

    assert unknown_fields(state) == []
    assert parse_version(state.version) >= parse_version(MINIMUM_VERSION)
    assert state.indicators is not None
    # Verified on the owner's TC001 and TC002 on 2026-12-07.
    assert len(state.indicators) == 3


async def test_the_version_is_new_enough(clock: Clock) -> None:
    version = await resolve(clock.device.version())

    assert parse_version(version) >= parse_version(MINIMUM_VERSION)


async def test_the_capabilities_are_those_of_the_model(
    clock: Clock, device_spec: DeviceSpec
) -> None:
    capabilities = await resolve(clock.device.capabilities())

    assert unknown_fields(capabilities) == []
    # Verified on the owner's TC001 and TC002 on 2026-12-07 (platform id and
    # size).
    assert capabilities.platform.id == device_spec.platform
    assert capabilities.display is not None
    assert (capabilities.display.width, capabilities.display.height) == (
        device_spec.width,
        device_spec.height,
    )
    # Verified on the owner's TC001 and TC002 on 2026-12-07.
    assert capabilities.fonts
    assert capabilities.overlays


async def test_the_display_state_is_read(clock: Clock) -> None:
    state = await resolve(clock.display.state())

    assert unknown_fields(state) == []
    assert isinstance(state.power, bool)


async def test_the_screen_has_the_size_of_the_display(
    clock: Clock, device_spec: DeviceSpec
) -> None:
    screen = await resolve(clock.display.screen())

    # Verified on the owner's TC001 and TC002 on 2026-12-07.
    assert (screen.width, screen.height) == (device_spec.width, device_spec.height)
    assert len(screen.pixels) == screen.width * screen.height
    assert all(0 <= pixel <= 0xFFFFFF for pixel in screen.pixels)
    # Only a sanity check: the picture is whatever the clock draws right now.
    assert len(screen.to_png()) > 0


async def test_the_app_list_is_read(clock: Clock) -> None:
    apps = await resolve(clock.apps.list())

    # Passed on the owner's TC001 and TC002 on 2026-12-09, according to the
    # owner. A non-empty list and each name once are what awtrix-linux did (it
    # listed the built-in apps). Nothing is assumed about which apps the owner
    # has.
    assert unknown_fields(apps) == []
    assert apps
    assert all(isinstance(app, AppInfo) for app in apps)
    names = [app.name for app in apps]
    assert len(names) == len(set(names))


async def test_the_time_app_offers_its_fields_for_reading(clock: Clock) -> None:
    """Read the settings of ``Time``, and change nothing.

    This test passed on the owner's TC001 and TC002 on 2026-12-09, according to
    the owner; run details are not recorded. The expectations follow the upstream
    description (the Time app offers settings, the colors are numbers from 0 to
    16777215 or null, the days are names) and what awtrix-linux answered. No
    hardware test changes the settings of a built-in app.
    """
    apps = await resolve(clock.apps.list())
    entries = [app for app in apps if app.name == "Time"]
    assert entries, "the clock lists no app named Time"
    config = await resolve(clock.apps.builtin_config("Time"))

    assert unknown_fields(config) == []
    assert entries[0].config is True
    assert config.name == "Time"
    assert config.fields
    assert config.warnings == []
    for field in config.fields:
        assert field.path
        assert field.key
        if field.type == "color":
            for raw in (field.value, field.default):
                assert raw is None or (
                    isinstance(raw, int)
                    and not isinstance(raw, bool)
                    and 0 <= raw <= 0xFFFFFF
                )
            assert (field.value_as_color() is None) == (field.value is None)
            assert (field.default_as_color() is None) == (field.default is None)
        elif field.type == "days":
            for raw in (field.value, field.default):
                assert isinstance(raw, list)
                assert all(isinstance(day, str) for day in raw)
        else:
            assert type(field.default) is type(field.value)


async def test_the_settings_are_read(clock: Clock, device_spec: DeviceSpec) -> None:
    """Read the settings of the clock, and change nothing.

    This test passed on the owner's TC001 and TC002 on 2026-12-09, according to
    the owner; run details are not recorded. The expectations follow the upstream
    description and what awtrix-linux answered. The model reads leniently, so the
    check of ``auto_transition`` fails only if the key is missing or null, or if
    the value is not a bool after parsing. Keys that the upstream documentation
    lists for the TC002 are expected on a TC002, and nothing is asserted about
    their absence on another clock, as a clock sends only the keys that it has.
    """
    settings = await resolve(clock.settings.get())

    unknown = unknown_fields(settings)
    assert unknown == [], f"the clock sent keys that the model lacks: {unknown}"
    assert isinstance(settings.auto_transition, bool), "autoTransition is no bool"
    assert type(settings.brightness) is int, "brightness is no int"
    assert 0 <= settings.brightness <= 255, "brightness is out of range"
    assert isinstance(settings.text_color, Color), "textColor is no color"
    assert settings.scroll is not None, "the clock sent no scroll object"
    assert settings.scroll.model_fields_set, "the scroll object is empty"
    assert settings.weekday_bar is not None, "the clock sent no weekdayBar"
    assert settings.weekday_bar.model_fields_set, "the weekday bar is empty"
    if device_spec.platform == "tc002":
        # Upstream lists these for the TC002 (some also for other platforms).
        # The TC002 sent them, according to the owner's pass of 2026-12-09.
        for name in (
            "clock_face",
            "calendar_animation",
            "enlarge_apps",
            "boot_sound",
            "music_source",
            "radio_volume",
        ):
            assert name in settings.model_fields_set, f"the TC002 sent no {name}"


async def test_the_audio_state_is_read(clock: Clock) -> None:
    """Read the audio state, and change nothing.

    This test was run by the owner on a TC001 and a TC002, and the owner reported
    that it passed. The expectation follows the upstream
    description and what awtrix-linux answered: every key of the answer is one
    that the models know, so that a new key shows up as a failure. It asserts
    nothing about what plays, as that is whatever the clock does right now.
    """
    state = await resolve(clock.audio.state())

    assert isinstance(state, AudioState)
    assert unknown_fields(state) == []


async def test_the_stations_are_read(clock: Clock, device_spec: DeviceSpec) -> None:
    """Read the list of radio stations of a TC002, and change nothing.

    This test was run by the owner on a TC002 (it is skipped on the TC001), and the
    owner reported that it passed. It runs for the TC002 only, as the
    stations are read from platforms with the routes for them, and that the TC002
    has them follows from an owner decision and from awtrix-linux, not from a
    clock. The list is whatever the owner has set, so only its shape is checked.
    No hardware test replaces the stations.
    """
    if device_spec.platform != "tc002":
        pytest.skip("the stations are read on the TC002 only")

    stations = await resolve(clock.audio.stations.get())

    assert unknown_fields(stations) == []
    assert all(isinstance(station, RadioStation) for station in stations)


async def test_the_melodies_are_read(clock: Clock) -> None:
    """Read the list of stored melodies, and change nothing.

    This test was run by the owner on a TC001 and a TC002, and the owner reported
    that it passed. The melodies are whatever the owner has
    stored, so only counts and storage numbers are checked: no name and no text
    of a melody is asserted or shown. Every key of the answer must be one that
    the models know. No hardware test saves or deletes a melody, and nothing is
    played.
    """
    result = await resolve(clock.audio.melodies.list())

    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)
    assert 0 <= result.used_bytes <= result.total_bytes
    assert all(isinstance(melody.valid, bool | None) for melody in result.melodies)


async def test_the_mp3s_are_read(clock: Clock) -> None:
    """Read the list of stored MP3 files, and change nothing.

    This test was run by the owner on a TC001 and a TC002, and the owner reported
    that it passed. The files are whatever the owner has
    stored, so only types, counts and storage numbers are checked: no name of a
    file or of a script is asserted or shown. Every key of the answer must be one
    that the models know. No hardware test uploads, renames or deletes an MP3
    file, and nothing is played.
    """
    result = await resolve(clock.audio.mp3.list())

    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)
    assert 0 <= result.used_bytes <= result.total_bytes
    # Plain loops that compare values, so that a failure cannot show a name.
    for file in result.files:
        size = file.size
        assert isinstance(size, int | None)
    for script in result.scripts or []:
        orphan = script.orphan
        assert isinstance(orphan, bool | None)
        for script_file in script.files or []:
            script_size = script_file.size
            assert isinstance(script_size, int | None)


async def test_the_files_are_read(clock: Clock) -> None:
    """Read the files of the four asset folders, and change nothing.

    This test was run by the owner on a TC001 and a TC002, and the owner reported
    that it passed. The files are whatever the owner has
    stored, so only types and storage numbers are checked: no name of a file is
    asserted or shown, and the order is not relied on. Every key of the answer
    must be one that the models know. Only the folders ``/ICONS``,
    ``/MELODIES``, ``/PALETTES`` and ``/MP3`` are listed, as the safe transport
    refuses any other folder. No hardware test uploads or deletes a file, and
    nothing is played.
    """
    for folder in ("/ICONS", "/MELODIES", "/PALETTES", "/MP3"):
        result = await resolve(clock.files.list(folder))

        assert unknown_fields(result) == []
        assert isinstance(result.used_bytes, int)
        assert isinstance(result.total_bytes, int)
        assert 0 <= result.used_bytes <= result.total_bytes
        # A plain loop that compares values, so that a failure cannot show a name.
        for file in result.files:
            size = file.size
            assert isinstance(size, int | None)
            name_is_text = isinstance(file.name, str | None)
            assert name_is_text


async def test_the_icon_origins_are_read(clock: Clock) -> None:
    """Read the links of the icons to their hubs, and change nothing.

    This test was run by the owner on a TC001 and a TC002, and the owner reported
    that it passed. The links are whatever the owner has
    stored, so only types are checked: no name, hub or slug is asserted or shown,
    and the order is not relied on. Every key of the answer must be one that the
    model knows. At most 64 links are expected, as the upstream documentation
    says. Only a GET of the links is sent, which the safe transport allows;
    nothing is renamed, saved or removed, and nothing is played.
    """
    origins = await resolve(clock.icons.origins())

    assert isinstance(origins, list)
    assert len(origins) <= 64
    # Plain loops over booleans, so that a failure cannot show a name or an address.
    for origin in origins:
        assert unknown_fields(origin) == []
        name_is_text = isinstance(origin.name, str | None)
        hub_is_text = isinstance(origin.hub, str | None)
        slug_is_text = isinstance(origin.slug, str | None)
        checksum_is_text = isinstance(origin.sha256, str | None)
        assert name_is_text
        assert hub_is_text
        assert slug_is_text
        assert checksum_is_text
