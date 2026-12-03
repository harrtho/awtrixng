"""Tests of the display routes against awtrix-linux.

They change the power switch and the global overlay. Each test starts with the
display on and without an overlay, and puts back what it found afterwards. What
a request does is read from the state of the clock; the display itself is not
looked at. The mood light has tests of its own, in ``test_moodlight.py``.
"""

from collections.abc import AsyncIterator

import pytest

from awtrixng import (
    UNSET,
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    DisplayState,
    Hsv,
    InvalidValueError,
    OverlaySettings,
    PaletteStop,
    Unset,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve
from tests.hues import HUES_IN_RANGE, HUES_TAKEN_FOR_OTHERS
from tests.unknown_fields import unknown_fields

_DEFAULTS = OverlaySettings(speed=1.0, palette=None, blend=True)
# Sixteen colors, which the clock reports as they are.
_SIXTEEN = [f"#{number:02X}4080" for number in range(0, 160, 10)]
# Settings that all differ from the defaults.
_CHANGED = OverlaySettings(speed=2.5, palette=_SIXTEEN, blend=False)


async def _state(clock: AwtrixClient | AsyncAwtrixClient) -> DisplayState:
    return await resolve(clock.display.state())


async def _settings(clock: AwtrixClient | AsyncAwtrixClient) -> OverlaySettings:
    settings = (await _state(clock)).overlay_settings
    assert settings is not None
    return settings


async def _overlays(clock: AwtrixClient | AsyncAwtrixClient) -> list[str]:
    """Return the names of the overlays of the clock, of which there are several."""
    overlays = (await resolve(clock.device.capabilities())).overlays
    assert overlays is not None
    assert len(overlays) > 1
    return overlays


async def _change_all(clock: AwtrixClient | AsyncAwtrixClient) -> str:
    """Set an overlay with the changed settings and return its name."""
    name = (await _overlays(clock))[0]
    await resolve(
        clock.display.set_overlay(name, speed=2.5, palette=_SIXTEEN, blend=False)
    )
    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (name, _CHANGED)
    return name


@pytest.fixture(autouse=True)
async def _restored_display(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> AsyncIterator[None]:
    """Start with a plain display, and put back what was there before."""
    before = await _state(clock)
    settings = before.overlay_settings
    assert settings is not None
    assert settings.speed is not None
    assert settings.blend is not None
    await resolve(clock.display.on())
    # A removal without settings also resets them, with or without an overlay.
    await resolve(clock.display.set_overlay(None))
    yield
    await resolve(clock.display.on() if before.power else clock.display.off())
    await resolve(
        clock.display.set_overlay(
            before.overlay,
            speed=settings.speed,
            palette=settings.palette,
            blend=settings.blend,
        )
    )
    assert await _state(clock) == before


def _request(body: object) -> Operation[None]:
    """Return a request with exactly this body."""
    return Operation(
        method="PATCH", path="/api/v1/display", json_body=body, parse=parse_ok
    )


async def test_state_is_read(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    state = await _state(clock)

    assert unknown_fields(state) == []
    assert state.model_fields_set == set(DisplayState.model_fields)
    assert state.overlay_settings is not None
    assert state.overlay_settings.model_fields_set == set(OverlaySettings.model_fields)
    assert (state.power, state.overlay, state.moodlight) == (True, None, None)
    assert state.overlay_settings == _DEFAULTS


async def test_display_is_switched_off_and_on(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    brightness = (await _state(clock)).brightness
    assert brightness
    off = (False, clock.display.off)
    on = (True, clock.display.on)

    # Switching to where the display is already succeeds as well.
    for power, switch in (off, off, on, on):
        await resolve(switch())

        state = await _state(clock)
        device = await resolve(clock.device.state())
        assert (state.power, device.matrix_power) == (power, power)
        assert (state.brightness, device.brightness) == (brightness, brightness)


async def test_overlay_can_be_changed_while_the_display_is_off(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.display.off())

    name = await _change_all(clock)

    state = await _state(clock)
    assert (state.power, state.overlay) == (False, name)


async def test_every_overlay_can_be_set(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    for name in await _overlays(clock):
        await resolve(clock.display.set_overlay(name))

        state = await _state(clock)
        assert (state.overlay, state.overlay_settings) == (name, _DEFAULTS)


async def test_case_of_a_name_does_not_matter(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    for name in await _overlays(clock):
        assert name.upper() != name

        await resolve(clock.display.set_overlay(name.upper()))

        assert (await _state(clock)).overlay == name


@pytest.mark.parametrize("empty", [None, ""])
async def test_removing_the_overlay_resets_the_settings(
    clock: AwtrixClient | AsyncAwtrixClient, empty: str | None
) -> None:
    await _change_all(clock)

    await resolve(clock.display.set_overlay(empty))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (None, _DEFAULTS)


@pytest.mark.parametrize("empty", [None, ""])
async def test_removal_without_an_overlay_resets_the_settings(
    clock: AwtrixClient | AsyncAwtrixClient, empty: str | None
) -> None:
    await resolve(clock.display.set_overlay(speed=2.5, palette=_SIXTEEN, blend=False))
    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (None, _CHANGED)

    await resolve(clock.display.set_overlay(empty))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (None, _DEFAULTS)


@pytest.mark.parametrize("speed", [UNSET, 4.0], ids=["alone", "with-speed"])
async def test_unknown_overlay_changes_nothing(
    clock: AwtrixClient | AsyncAwtrixClient, speed: float | Unset
) -> None:
    await _change_all(clock)
    before = await _state(clock)

    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock.display.set_overlay("no-such-overlay", speed=speed))

    assert (caught.value.code, caught.value.field) == ("validationFailed", "overlay")
    assert await _state(clock) == before


async def test_unknown_palette_changes_nothing(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _change_all(clock)
    before = await _state(clock)
    other = (await _overlays(clock))[1]

    with pytest.raises(InvalidValueError) as caught:
        await resolve(
            clock.display.set_overlay(other, speed=4, palette="no-such-palette")
        )

    assert (caught.value.code, caught.value.field) == (
        "validationFailed",
        "overlaySettings.palette",
    )
    assert await _state(clock) == before


@pytest.mark.parametrize("speed", [0.1, 0.333, 1.0, 2.5, 10.0])
async def test_speed_is_stored(
    clock: AwtrixClient | AsyncAwtrixClient, speed: float
) -> None:
    await resolve(clock.display.set_overlay(speed=speed))

    # The clock holds the number with less precision.
    assert (await _settings(clock)).speed == pytest.approx(speed)


async def test_speed_that_was_read_can_be_sent_back(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.display.set_overlay(speed=0.1))
    speed = (await _settings(clock)).speed
    assert speed is not None
    assert speed != 0.1

    await resolve(clock.display.set_overlay(speed=speed))

    assert (await _settings(clock)).speed == speed


async def test_built_in_palette_is_reported_as_colors(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    names = (await resolve(clock.device.capabilities())).palettes
    assert names
    reported = []

    for name in names:
        await resolve(clock.display.set_overlay(palette=name))
        palette = (await _settings(clock)).palette
        assert isinstance(palette, list)
        assert [Color.from_hex(color).to_hex() for color in palette] == palette
        assert len(palette) == 16
        reported.append(palette)

        await resolve(clock.display.set_overlay(palette=name.upper()))
        assert (await _settings(clock)).palette == palette

    # Each name stands for colors of its own.
    assert len({tuple(palette) for palette in reported}) == len(names)


async def _check_sixteen_colors(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> list[Color]:
    """Return the reported palette, once checked to be 16 hex colors.

    It is also sent back, which must not change it.
    """
    palette = (await _settings(clock)).palette
    assert isinstance(palette, list)
    colors = [Color.from_hex(entry) for entry in palette]
    assert [color.to_hex() for color in colors] == palette
    assert len(colors) == 16

    await resolve(clock.display.set_overlay(palette=palette))
    assert (await _settings(clock)).palette == palette
    return colors


@pytest.mark.parametrize(
    ("colors", "reported"),
    [
        (["#123456"], ["#123456"] * 16),
        ([Hsv(120, 100, 100)], ["#00FF00"] * 16),
        (_SIXTEEN, _SIXTEEN),
    ],
    ids=["hex", "hsv", "sixteen"],
)
async def test_colors_are_reported_as_sixteen(
    clock: AwtrixClient | AsyncAwtrixClient,
    colors: list[Hsv | str],
    reported: list[str],
) -> None:
    await resolve(clock.display.set_overlay(palette=colors))

    palette = await _check_sixteen_colors(clock)

    assert [color.to_hex() for color in palette] == reported


async def _palette_for_hue(
    clock: AwtrixClient | AsyncAwtrixClient, hue: int
) -> list[str]:
    """Return the palette after reset settings were given the color of a hue."""
    await resolve(clock.display.set_overlay(None))
    await resolve(clock.display.set_overlay(palette=[Hsv(hue, 100, 100)]))
    palette = (await _settings(clock)).palette
    assert isinstance(palette, list)
    return palette


@pytest.mark.parametrize("hue", HUES_IN_RANGE)
async def test_hue_in_range_is_reported_as_the_color_of_its_angle(
    clock: AwtrixClient | AsyncAwtrixClient, hue: int
) -> None:
    reported = await _palette_for_hue(clock, hue)

    assert reported == await _palette_for_hue(clock, hue % 360)


@pytest.mark.parametrize(("hue", "taken_for"), HUES_TAKEN_FOR_OTHERS)
async def test_hue_out_of_range_is_reported_as_another_color(
    clock: AwtrixClient | AsyncAwtrixClient, hue: int, taken_for: int
) -> None:
    body = {"overlaySettings": {"palette": [["HSV", hue, 100, 100]]}}
    await resolve(clock._send(_request(body)))
    reported = (await _settings(clock)).palette

    assert reported == await _palette_for_hue(clock, taken_for)
    assert reported != await _palette_for_hue(clock, hue % 360)


async def test_colors_in_between_are_mixed_from_the_given_ones(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    # Red, green and blue, each in another form.
    await resolve(clock.display.set_overlay(palette=[(200, 0, 0), 0x00C800, "00f"]))

    palette = await _check_sixteen_colors(clock)

    given = {Color(200, 0, 0), Color(0, 200, 0), Color(0, 0, 255)}
    assert (palette[0], palette[-1]) == (Color(200, 0, 0), Color(0, 0, 255))
    assert not given & set(palette[1:-1])
    # Only the middle color has green. All colors in between have some of it,
    # more the closer they are to the middle.
    green = [color.g for color in palette]
    assert (green[0], green[-1]) == (0, 0)
    assert min(green[1:-1]) > 0
    assert green[:8] == sorted(set(green[:8]))
    assert green[8:] == sorted(set(green[8:]), reverse=True)


async def test_colors_with_positions_are_reported_as_sixteen(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    stops = [
        PaletteStop(color="#204060", pos=0),
        PaletteStop(color="#A0C0E0", pos=100),
    ]

    await resolve(clock.display.set_overlay(palette=stops))

    palette = await _check_sixteen_colors(clock)
    assert (palette[0], palette[-1]) == (Color(32, 64, 96), Color(160, 192, 224))


@pytest.mark.parametrize("pos", [-1, 101])
async def test_position_outside_the_range_is_refused(
    clock: AwtrixClient | AsyncAwtrixClient, pos: int
) -> None:
    stops = [PaletteStop(color="#204060", pos=0), PaletteStop(color="#A0C0E0", pos=pos)]

    with pytest.raises(InvalidValueError):
        await resolve(clock.display.set_overlay(palette=stops))


@pytest.mark.parametrize("empty", [None, ""])
async def test_palette_is_removed(
    clock: AwtrixClient | AsyncAwtrixClient, empty: str | None
) -> None:
    await _change_all(clock)

    await resolve(clock.display.set_overlay(palette=empty))

    assert (await _settings(clock)).palette is None


@pytest.mark.parametrize("blend", [False, True])
async def test_blend_is_stored_without_a_palette(
    clock: AwtrixClient | AsyncAwtrixClient, blend: bool
) -> None:
    await resolve(clock.display.set_overlay(blend=blend))

    assert await _settings(clock) == OverlaySettings(
        speed=1.0, palette=None, blend=blend
    )


async def test_omitted_speed_and_palette_go_back_to_their_defaults(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    name = await _change_all(clock)

    await resolve(clock.display.set_overlay(blend=False))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (
        name,
        OverlaySettings(speed=1.0, palette=None, blend=False),
    )


async def test_omitted_palette_and_blend_go_back_to_their_defaults(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    name = await _change_all(clock)

    await resolve(clock.display.set_overlay(speed=4))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (
        name,
        OverlaySettings(speed=4.0, palette=None, blend=True),
    )


async def test_omitted_speed_and_blend_go_back_to_their_defaults(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    name = await _change_all(clock)

    await resolve(clock.display.set_overlay(palette=_SIXTEEN[::-1]))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (
        name,
        OverlaySettings(speed=1.0, palette=_SIXTEEN[::-1], blend=True),
    )


async def test_empty_settings_reset_all_of_them(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    name = await _change_all(clock)

    await resolve(clock._send(_request({"overlaySettings": {}})))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (name, _DEFAULTS)


async def test_another_overlay_keeps_the_settings(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    first = await _change_all(clock)
    second = (await _overlays(clock))[1]

    for name in (second, first, first):
        await resolve(clock.display.set_overlay(name))

        state = await _state(clock)
        assert (state.overlay, state.overlay_settings) == (name, _CHANGED)


async def test_another_overlay_can_come_with_settings(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _change_all(clock)
    second = (await _overlays(clock))[1]

    await resolve(clock.display.set_overlay(second, speed=4))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (
        second,
        OverlaySettings(speed=4.0, palette=None, blend=True),
    )


async def test_settings_without_an_overlay_are_kept_for_the_next_one(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.display.set_overlay(speed=2.5, palette=_SIXTEEN, blend=False))
    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (None, _CHANGED)

    name = (await _overlays(clock))[0]
    await resolve(clock.display.set_overlay(name))

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (name, _CHANGED)


@pytest.mark.parametrize(("speed", "stored"), [(100, 10.0), (0, 0.1), (-1, 0.1)])
async def test_clock_changes_a_speed_out_of_range(
    clock: AwtrixClient | AsyncAwtrixClient, speed: int, stored: float
) -> None:
    await resolve(clock._send(_request({"overlaySettings": {"speed": speed}})))

    assert (await _settings(clock)).speed == pytest.approx(stored)


@pytest.mark.parametrize("count", [0, 17])
async def test_clock_refuses_a_palette_of_this_length(
    clock: AwtrixClient | AsyncAwtrixClient, count: int
) -> None:
    await _change_all(clock)
    before = await _state(clock)
    palette = ["#102030"] * count

    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock.display.set_overlay(speed=4, palette=palette))

    assert caught.value.field == "overlaySettings.palette"
    assert await _state(clock) == before


@pytest.mark.parametrize("empty", [None, ""])
@pytest.mark.parametrize(
    ("speed", "palette", "blend", "expected"),
    [
        (
            3.0,
            _SIXTEEN[::-1],
            False,
            OverlaySettings(speed=3.0, palette=_SIXTEEN[::-1], blend=False),
        ),
        (4.0, UNSET, UNSET, OverlaySettings(speed=4.0, palette=None, blend=True)),
    ],
    ids=["all", "speed"],
)
async def test_settings_that_come_with_a_removal_are_kept(
    clock: AwtrixClient | AsyncAwtrixClient,
    empty: str | None,
    speed: float,
    palette: list[str] | Unset,
    blend: bool | Unset,
    expected: OverlaySettings,
) -> None:
    await _change_all(clock)

    await resolve(
        clock.display.set_overlay(empty, speed=speed, palette=palette, blend=blend)
    )

    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (None, expected)

    name = (await _overlays(clock))[0]
    await resolve(clock.display.set_overlay(name))
    assert await _settings(clock) == expected


async def test_empty_body_changes_nothing(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _change_all(clock)
    before = await _state(clock)

    await resolve(clock._send(_request({})))

    assert await _state(clock) == before


async def test_settings_cannot_be_null(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _change_all(clock)
    before = await _state(clock)

    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock._send(_request({"overlaySettings": None})))

    assert caught.value.field == "overlaySettings"
    assert await _state(clock) == before
