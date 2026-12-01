"""Tests of the mood light routes against awtrix-linux.

They set and clear the mood light, and change the power switch and the global
overlay. Each test starts with the display on, without an overlay and with the
light off, and puts back what the state showed before. The color and the
brightness that the clock remembers for a light that is off cannot be read, so
they cannot be restored in general. A test leaves those of a new clock, white and
120, unless the light was on before. That is enough, as the tests expect a new
clock. What a request does is read from the state of the clock; the display
itself is not looked at.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    ColorValue,
    DisplayState,
    Hsv,
    InvalidValueError,
    MoodlightState,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

# What a new clock gives a light that was never given a color or a brightness.
_NEW_COLOR = Color(255, 255, 255)
_NEW_BRIGHTNESS = 120

_BLUE = Color(36, 104, 172)
_BROWN = Color(160, 80, 16)
_BLACK = Color(0, 0, 0)


async def _state(clock: AwtrixClient | AsyncAwtrixClient) -> DisplayState:
    return await resolve(clock.display.state())


async def _light(clock: AwtrixClient | AsyncAwtrixClient) -> MoodlightState:
    """Return the mood light, which must be on."""
    light = (await _state(clock)).moodlight
    assert light is not None
    return light


async def _set(
    clock: AwtrixClient | AsyncAwtrixClient,
    *,
    color: ColorValue | None = None,
    kelvin: int | None = None,
    brightness: int | None = None,
) -> None:
    await resolve(
        clock.display.set_moodlight(color=color, kelvin=kelvin, brightness=brightness)
    )


async def _clear(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    await resolve(clock.display.clear_moodlight())


async def _color_of_kelvin(
    clock: AwtrixClient | AsyncAwtrixClient, kelvin: int
) -> Color:
    """Return the color that the light has for a color temperature."""
    await _set(clock, kelvin=kelvin)
    color = (await _light(clock)).color
    assert color is not None
    return color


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
    await resolve(clock.display.set_overlay(None))
    await _clear(clock)
    yield
    await _set(clock, color=_NEW_COLOR, brightness=_NEW_BRIGHTNESS)
    await _clear(clock)
    light = before.moodlight
    if light is not None:
        await _set(clock, color=light.color, brightness=light.brightness)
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
        method="PUT",
        path="/api/v1/display/moodlight",
        json_body=body,
        parse=parse_ok,
    )


async def _switch_on_with_remembered_values(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    """Switch the light on without giving a color or a brightness.

    The library builds no such request, but the clock takes a body whose only key
    it does not know.
    """
    await resolve(clock._send(_request({"unknown": True})))


async def _brightnesses(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> tuple[int | None, int | None, Any]:
    """Return the brightness of the display, of the device and in the settings."""
    settings: Operation[Any] = Operation(
        method="GET",
        path="/api/v1/settings",
        parse=lambda status, headers, content: json.loads(content),
    )
    return (
        (await _state(clock)).brightness,
        (await resolve(clock.device.state())).brightness,
        (await resolve(clock._send(settings)))["brightness"],
    )


async def test_light_is_reported(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    state = await _state(clock)

    assert unknown_fields(state) == []
    assert state.moodlight is not None
    assert state.moodlight.model_fields_set == set(MoodlightState.model_fields)
    assert state.moodlight == MoodlightState(color=_BLUE, brightness=70)


@pytest.mark.parametrize("brightness", [0, 255])
async def test_brightness_at_an_end_is_stored(
    clock: AwtrixClient | AsyncAwtrixClient, brightness: int
) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    await _set(clock, brightness=brightness)

    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=brightness)


async def test_values_that_are_left_out_are_kept(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    await _set(clock, brightness=15)
    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=15)

    await _set(clock, color=_BROWN)
    assert await _light(clock) == MoodlightState(color=_BROWN, brightness=15)

    await _set(clock, kelvin=3500)
    warm = await _light(clock)
    assert warm.color not in (None, _BLUE, _BROWN)
    assert warm.brightness == 15

    await _set(clock, brightness=33)
    assert await _light(clock) == MoodlightState(color=warm.color, brightness=33)


async def test_color_and_brightness_are_kept_across_clearing(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    warm = await _color_of_kelvin(clock, 3500)

    await _set(clock, color=_BLUE, brightness=70)
    await _clear(clock)
    await _set(clock, brightness=15)
    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=15)

    await _clear(clock)
    await _set(clock, color=_BROWN)
    assert await _light(clock) == MoodlightState(color=_BROWN, brightness=15)

    await _clear(clock)
    await _set(clock, kelvin=3500)
    assert await _light(clock) == MoodlightState(color=warm, brightness=15)


async def test_kelvin_is_reported_as_a_color(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    await _set(clock, kelvin=1000)
    low = await _light(clock)
    assert low.color is not None
    assert low.color.r > low.color.g > low.color.b
    assert low.brightness == 70

    await _set(clock, kelvin=40000)
    high = await _light(clock)
    assert high.color is not None
    assert high.color.r < high.color.g < high.color.b
    assert high.brightness == 70

    await _set(clock, color=_BROWN)
    assert await _light(clock) == MoodlightState(color=_BROWN, brightness=70)


@pytest.mark.parametrize(("kelvin", "end"), [(999, 1000), (40001, 40000)])
async def test_clock_uses_an_end_of_the_range_for_a_kelvin_beyond_it(
    clock: AwtrixClient | AsyncAwtrixClient, kelvin: int, end: int
) -> None:
    expected = await _color_of_kelvin(clock, end)
    await _set(clock, color=_BLUE, brightness=70)

    await resolve(clock._send(_request({"kelvin": kelvin})))

    assert await _light(clock) == MoodlightState(color=expected, brightness=70)


@pytest.mark.parametrize(("brightness", "stored"), [(256, 0), (266, 10)])
async def test_clock_stores_another_brightness_beyond_the_range(
    clock: AwtrixClient | AsyncAwtrixClient, brightness: int, stored: int
) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    await resolve(clock._send(_request({"brightness": brightness})))

    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=stored)


async def test_clock_takes_kelvin_instead_of_a_color(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    warm = await _color_of_kelvin(clock, 3500)
    await _set(clock, color=_BLUE, brightness=70)

    body = {"color": _BROWN.to_hex(), "kelvin": 3500}
    await resolve(clock._send(_request(body)))

    assert await _light(clock) == MoodlightState(color=warm, brightness=70)


@pytest.mark.parametrize(
    ("color", "reported"),
    [
        ("#A05010", _BROWN),
        (Hsv(120, 100, 100), Color(0, 255, 0)),
        (Hsv(-120, 100, 100), Color(0, 0, 255)),
        (Hsv(480, 100, 100), Color(0, 255, 0)),
        ("#000000", _BLACK),
        (Hsv(120, 100, 0), _BLACK),
    ],
    ids=["hex", "hsv", "negative-hue", "large-hue", "black", "hsv-black"],
)
@pytest.mark.parametrize("light_on", [True, False], ids=["on", "off"])
async def test_color_is_reported_as_rgb(
    clock: AwtrixClient | AsyncAwtrixClient,
    color: ColorValue,
    reported: Color,
    light_on: bool,
) -> None:
    await _set(clock, color="#102030", brightness=70)
    if not light_on:
        await _clear(clock)

    await _set(clock, color=color)

    # Black as well leaves the light on.
    assert await _light(clock) == MoodlightState(color=reported, brightness=70)


# Forms of a hex color that the library does not send.
@pytest.mark.parametrize(
    ("text", "reported"),
    [
        ("A05010", _BROWN),
        ("a05010", _BROWN),
        ("2468AC", _BLUE),
        ("#abc", Color(170, 187, 204)),
        ("abc", Color(170, 187, 204)),
    ],
)
async def test_clock_reads_other_forms_of_a_hex_color(
    clock: AwtrixClient | AsyncAwtrixClient, text: str, reported: Color
) -> None:
    await _set(clock, color="#102030", brightness=70)

    await resolve(clock._send(_request({"color": text})))

    assert await _light(clock) == MoodlightState(color=reported, brightness=70)


@pytest.mark.parametrize("color", ["teal", "#2468ACFF", [36, 104], None, ""])
@pytest.mark.parametrize("light_on", [True, False], ids=["on", "off"])
async def test_invalid_color_changes_nothing(
    clock: AwtrixClient | AsyncAwtrixClient, color: object, light_on: bool
) -> None:
    await _set(clock, color=_BLUE, brightness=70)
    if not light_on:
        await _clear(clock)
    before = await _state(clock)

    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock._send(_request({"color": color, "brightness": 15})))

    assert (caught.value.code, caught.value.field) == ("validationFailed", "color")
    assert await _state(clock) == before
    # Nor has what the clock remembers, which a light that is off does not show.
    await _switch_on_with_remembered_values(clock)
    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=70)


@pytest.mark.parametrize("light_on", [True, False], ids=["on", "off"])
async def test_empty_body_is_refused(
    clock: AwtrixClient | AsyncAwtrixClient, light_on: bool
) -> None:
    await _set(clock, color=_BLUE, brightness=70)
    if not light_on:
        await _clear(clock)
    before = await _state(clock)

    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock._send(_request({})))

    assert (caught.value.code, caught.value.field) == ("validationFailed", None)
    assert await _state(clock) == before
    await _switch_on_with_remembered_values(clock)
    assert await _light(clock) == MoodlightState(color=_BLUE, brightness=70)


async def test_light_is_cleared(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    await _set(clock, color=_BLUE, brightness=70)

    # Clearing a light that is off succeeds as well.
    for _ in range(2):
        await _clear(clock)

        assert (await _state(clock)).moodlight is None


async def test_light_can_be_set_while_the_display_is_off(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    light = MoodlightState(color=_BLUE, brightness=70)
    await resolve(clock.display.off())

    await _set(clock, color=_BLUE, brightness=70)

    state = await _state(clock)
    assert (state.power, state.moodlight) == (False, light)
    await resolve(clock.display.on())
    state = await _state(clock)
    assert (state.power, state.moodlight) == (True, light)


async def test_switching_the_display_keeps_the_light(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    light = MoodlightState(color=_BLUE, brightness=70)
    await _set(clock, color=_BLUE, brightness=70)

    for power, switch in ((False, clock.display.off), (True, clock.display.on)):
        await resolve(switch())

        state = await _state(clock)
        assert (state.power, state.moodlight) == (power, light)


async def test_light_can_be_cleared_while_the_display_is_off(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await _set(clock, color=_BLUE, brightness=70)
    await resolve(clock.display.off())

    await _clear(clock)

    state = await _state(clock)
    assert (state.power, state.moodlight) == (False, None)
    await resolve(clock.display.on())
    state = await _state(clock)
    assert (state.power, state.moodlight) == (True, None)


async def test_light_and_overlay_leave_each_other_as_they_are(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    light = MoodlightState(color=_BLUE, brightness=70)
    overlays = (await resolve(clock.device.capabilities())).overlays
    assert overlays is not None
    first, second = overlays[:2]
    await resolve(clock.display.set_overlay(first, speed=2.5, blend=False))
    plain = await _state(clock)

    await _set(clock, color=_BLUE, brightness=70)
    state = await _state(clock)
    assert (state.overlay, state.overlay_settings) == (first, plain.overlay_settings)

    await resolve(clock.display.set_overlay(second))
    state = await _state(clock)
    assert (state.overlay, state.moodlight) == (second, light)

    await resolve(clock.display.set_overlay(None))
    state = await _state(clock)
    assert (state.overlay, state.moodlight) == (None, light)

    await resolve(clock.display.set_overlay(first, speed=4))
    changed = await _state(clock)
    assert (changed.overlay, changed.moodlight) == (first, light)

    await _clear(clock)
    state = await _state(clock)
    assert (state.overlay, state.overlay_settings, state.moodlight) == (
        first,
        changed.overlay_settings,
        None,
    )


@pytest.mark.parametrize("power", [True, False], ids=["display-on", "display-off"])
async def test_brightness_of_the_light_is_reported_while_it_is_on(
    clock: AwtrixClient | AsyncAwtrixClient, power: bool
) -> None:
    if not power:
        await resolve(clock.display.off())
    usual, device, setting = await _brightnesses(clock)
    assert usual == device
    assert usual not in (0, 33, 201)

    for brightness in (33, 0, 201):
        await _set(clock, brightness=brightness)

        assert await _brightnesses(clock) == (brightness, brightness, setting)

    await _clear(clock)
    assert await _brightnesses(clock) == (usual, usual, setting)
