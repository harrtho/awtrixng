"""Tests of the screen capture against awtrix-linux.

They change the power switch, the global overlay, the mood light, the indicators
and one notification, and put each back, which the fixture checks. The picture
is what the clock draws at that moment, so no test compares two whole captures.
A change shows after a moment, so a test reads captures until it sees what it
waits for, or a deadline has passed.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    DisplayState,
    IndicatorState,
    NotFoundError,
    Screen,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve
from tests.png import decode_rgb_png
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_NEW_COLOR = Color(255, 255, 255)
_NEW_BRIGHTNESS = 120
_PURPLE = Color(144, 32, 192)
_GREEN = Color(0, 255, 0)
_BLACK = Color(0, 0, 0)

_DEADLINE = 5.0
_STEP = 0.2
_NOTIFICATION = "capture-test"


async def _state(clock: _Clock) -> DisplayState:
    return await resolve(clock.display.state())


async def _indicators(clock: _Clock) -> list[IndicatorState]:
    state = await resolve(clock.device.state())
    assert state.indicators is not None
    return state.indicators


async def _capture(clock: _Clock) -> Screen:
    return await resolve(clock.display.screen())


async def _wait_for(clock: _Clock, wanted: Callable[[Screen], bool]) -> Screen:
    """Return the first capture that is as wanted, or fail at the deadline."""
    end = time.monotonic() + _DEADLINE
    while True:
        screen = await _capture(clock)
        if wanted(screen):
            return screen
        if time.monotonic() > end:
            pytest.fail(f"the screen did not change as expected within {_DEADLINE} s")
        await asyncio.sleep(_STEP)


def _all_are(color: Color) -> Callable[[Screen], bool]:
    packed = color.r << 16 | color.g << 8 | color.b
    return lambda screen: all(value == packed for value in screen.pixels)


def _notification_request(method: str, path: str, body: object) -> Operation[None]:
    return Operation(method=method, path=path, json_body=body, parse=parse_ok)


async def _show_notification(clock: _Clock) -> None:
    """Show a notification that stays until it is dismissed.

    The library builds no such request yet.
    """
    body = {"text": "capture", "hold": True, "name": _NOTIFICATION}
    await resolve(
        clock._send(_notification_request("POST", "/api/v1/notifications", body))
    )


async def _dismiss_notification(clock: _Clock) -> None:
    path = f"/api/v1/notifications/{_NOTIFICATION}"
    try:
        await resolve(clock._send(_notification_request("DELETE", path, None)))
    except NotFoundError:
        pass


async def _clear_indicators(clock: _Clock) -> None:
    for number in range(1, 4):
        await resolve(clock.indicators.clear(number))


@pytest.fixture(autouse=True)
async def _restored_clock(clock: _Clock) -> AsyncIterator[None]:
    """Start with a plain display, and put back what was there before."""
    display = await _state(clock)
    indicators = await _indicators(clock)
    settings = display.overlay_settings
    assert settings is not None
    assert settings.speed is not None
    assert settings.blend is not None
    await resolve(clock.display.on())
    await resolve(clock.display.set_overlay(None))
    await resolve(clock.display.clear_moodlight())
    await _clear_indicators(clock)
    await _dismiss_notification(clock)
    yield
    await _dismiss_notification(clock)
    await _clear_indicators(clock)
    for number, indicator in enumerate(indicators, start=1):
        if indicator.on:
            await resolve(
                clock.indicators.set(
                    number,
                    color=indicator.color,
                    blink_ms=indicator.blink_ms or 0,
                    fade_ms=indicator.fade_ms or 0,
                )
            )
    # What a new clock gives a light that was never set, as the mood light tests do.
    await resolve(
        clock.display.set_moodlight(color=_NEW_COLOR, brightness=_NEW_BRIGHTNESS)
    )
    await resolve(clock.display.clear_moodlight())
    light = display.moodlight
    if light is not None:
        await resolve(
            clock.display.set_moodlight(color=light.color, brightness=light.brightness)
        )
    await resolve(clock.display.on() if display.power else clock.display.off())
    await resolve(
        clock.display.set_overlay(
            display.overlay,
            speed=settings.speed,
            palette=settings.palette,
            blend=settings.blend,
        )
    )
    assert await _state(clock) == display
    assert await _indicators(clock) == indicators


async def test_size_and_shape_of_the_answer(clock: _Clock) -> None:
    capabilities = await resolve(clock.device.capabilities())
    assert capabilities.display is not None

    screen = await _capture(clock)

    assert (screen.width, screen.height) == (
        capabilities.display.width,
        capabilities.display.height,
    )
    assert unknown_fields(screen) == []
    assert screen.model_fields_set == {"width", "height", "pixels"}
    assert len(screen.pixels) == screen.width * screen.height
    assert all(0 <= value <= 0xFFFFFF for value in screen.pixels)
    assert len(screen.rows()) == screen.height


async def test_display_that_is_off_turns_black(clock: _Clock) -> None:
    await resolve(clock.display.off())

    screen = await _wait_for(clock, _all_are(_BLACK))

    assert set(screen.pixels) == {0}
    assert screen.pixel(0, 0) == _BLACK


async def test_display_that_is_switched_on_again_is_not_black(clock: _Clock) -> None:
    await resolve(clock.display.off())
    await _wait_for(clock, _all_are(_BLACK))
    await resolve(clock.display.set_moodlight(color=_PURPLE))

    # While it is off, the light is not seen.
    assert set((await _capture(clock)).pixels) == {0}

    await resolve(clock.display.on())

    screen = await _wait_for(clock, _all_are(_PURPLE))
    assert screen.pixel(0, 0) == _PURPLE


@pytest.mark.parametrize("brightness", [255, 70, 0])
async def test_mood_light_has_its_color_at_every_brightness(
    clock: _Clock, brightness: int
) -> None:
    await resolve(clock.display.set_moodlight(color=_PURPLE, brightness=brightness))

    screen = await _wait_for(clock, _all_are(_PURPLE))

    assert {color for row in screen.rows() for color in row} == {_PURPLE}


async def test_mood_light_hides_overlay_indicators_and_notification(
    clock: _Clock,
) -> None:
    capabilities = await resolve(clock.device.capabilities())
    assert capabilities.overlays
    await resolve(clock.display.set_overlay(capabilities.overlays[0]))
    await resolve(clock.indicators.set(1, color=_GREEN))
    await _show_notification(clock)
    await resolve(clock.display.set_moodlight(color=_PURPLE))

    await _wait_for(clock, _all_are(_PURPLE))

    # Once more, as a picture that changes could show up late.
    assert _all_are(_PURPLE)(await _capture(clock))


# The pixels of each indicator on the right-hand border of a display of 52 by 16
# pixels, as (column, row). The first indicator is at the top, the last at the
# bottom.
_INDICATOR_PIXELS = {
    1: [(50, 0), (51, 0), (51, 1)],
    2: [(51, 7), (51, 8)],
    3: [(51, 14), (50, 15), (51, 15)],
}


@pytest.mark.parametrize("number", [1, 2, 3])
async def test_indicator_appears_at_its_place(clock: _Clock, number: int) -> None:
    before = await _capture(clock)
    if (before.width, before.height) != (52, 16):
        pytest.skip("the places of the indicators are known for 52 by 16 pixels")
    places = _INDICATOR_PIXELS[number]
    others = [
        place
        for other, other_places in _INDICATOR_PIXELS.items()
        if other != number
        for place in other_places
    ]
    assert all(before.pixel(x, y) != _GREEN for x, y in places)

    await resolve(clock.indicators.set(number, color=_GREEN))

    screen = await _wait_for(
        clock, lambda screen: all(screen.pixel(x, y) == _GREEN for x, y in places)
    )
    assert all(screen.pixel(x, y) != _GREEN for x, y in others)


async def test_png_shows_what_the_rows_hold(clock: _Clock) -> None:
    screen = await _capture(clock)

    width, height, png_rows = decode_rgb_png(screen.to_png(scale=2))

    assert (width, height) == (screen.width * 2, screen.height * 2)
    expected = [
        [(color.r, color.g, color.b) for color in row for _ in range(2)]
        for row in screen.rows()
        for _ in range(2)
    ]
    assert png_rows == expected
