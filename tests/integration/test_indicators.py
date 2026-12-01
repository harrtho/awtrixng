"""Tests of the indicator routes against awtrix-linux.

They change the indicators and switch all of them off before and after each
test. What the indicators do is read from the state of the clock; the display
itself is not looked at.
"""

from collections.abc import AsyncIterator

import pytest

from awtrixng import (
    UNSET,
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    Hsv,
    IndicatorState,
    InvalidValueError,
    NotFoundError,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve

_BLACK = Color(0, 0, 0)
_TEAL = Color(18, 154, 180)
_ORANGE = Color(240, 130, 20)
# What the state shows for an indicator after it was cleared.
_CLEARED = IndicatorState(on=False, color=_BLACK, blink_ms=0, fade_ms=0)


async def _indicators(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> list[IndicatorState]:
    state = await resolve(clock.device.state())
    assert state.indicators is not None
    return state.indicators


async def _indicator(
    clock: AwtrixClient | AsyncAwtrixClient, number: int
) -> IndicatorState:
    return (await _indicators(clock))[number - 1]


async def _clear_all(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    for number in range(1, 4):
        await resolve(clock.indicators.clear(number))


@pytest.fixture(autouse=True)
async def _cleared_indicators(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> AsyncIterator[None]:
    """Switch all indicators off, also for the tests that run afterwards."""
    await _clear_all(clock)
    yield
    await _clear_all(clock)


def _request(method: str, number: int, body: object = UNSET) -> Operation[None]:
    """Return a request that the library refuses to build."""
    return Operation(
        method=method,
        path=f"/api/v1/indicators/{number}",
        json_body=body,
        parse=parse_ok,
    )


@pytest.mark.parametrize("number", [1, 2, 3])
async def test_color_and_blinking_are_set(
    clock: AwtrixClient | AsyncAwtrixClient, number: int
) -> None:
    await resolve(clock.indicators.set(number, color=_TEAL, blink_ms=500))

    expected = [_CLEARED] * 3
    expected[number - 1] = IndicatorState(on=True, color=_TEAL, blink_ms=500, fade_ms=0)
    assert await _indicators(clock) == expected


async def test_blinking_and_fading_do_not_carry_over(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.indicators.set(1, color=_TEAL, blink_ms=500))

    await resolve(clock.indicators.set(1, fade_ms=900))
    assert await _indicator(clock, 1) == IndicatorState(
        on=True, color=_TEAL, blink_ms=0, fade_ms=900
    )

    await resolve(clock.indicators.set(1, blink_ms=250))
    assert await _indicator(clock, 1) == IndicatorState(
        on=True, color=_TEAL, blink_ms=250, fade_ms=0
    )

    await resolve(clock.indicators.set(1, blink_ms=250, fade_ms=900))
    await resolve(clock.indicators.set(1, color=_ORANGE))
    assert await _indicator(clock, 1) == IndicatorState(
        on=True, color=_ORANGE, blink_ms=0, fade_ms=0
    )


@pytest.mark.parametrize(
    "color",
    [None, "#000000", Hsv(120, 100, 0)],
    ids=["null", "black", "hsv-black"],
)
async def test_null_and_black_turn_off_and_leave_the_color(
    clock: AwtrixClient | AsyncAwtrixClient, color: str | Hsv | None
) -> None:
    await resolve(clock.indicators.set(2, color=_TEAL, blink_ms=500))
    assert await _indicator(clock, 2) == IndicatorState(
        on=True, color=_TEAL, blink_ms=500, fade_ms=0
    )

    await resolve(clock.indicators.set(2, color=color))

    assert await _indicator(clock, 2) == IndicatorState(
        on=False, color=_TEAL, blink_ms=0, fade_ms=0
    )


async def test_time_alone_leaves_an_indicator_off(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.indicators.set(3, color=_TEAL))
    await resolve(clock.indicators.set(3, color=None))

    await resolve(clock.indicators.set(3, blink_ms=500))

    assert await _indicator(clock, 3) == IndicatorState(
        on=False, color=_TEAL, blink_ms=500, fade_ms=0
    )


@pytest.mark.parametrize(
    ("hue", "color"),
    [(0, Color(255, 0, 0)), (120, Color(0, 255, 0)), (240, Color(0, 0, 255))],
)
async def test_hsv_color_is_converted_by_the_clock(
    clock: AwtrixClient | AsyncAwtrixClient, hue: int, color: Color
) -> None:
    await resolve(clock.indicators.set(1, color=Hsv(hue, 100, 100)))

    assert await _indicator(clock, 1) == IndicatorState(
        on=True, color=color, blink_ms=0, fade_ms=0
    )


@pytest.mark.parametrize(
    ("blink_ms", "fade_ms"),
    [(65535, 0), (0, 65535), (500, 900), (65535, 65535)],
)
async def test_times_are_stored_as_sent(
    clock: AwtrixClient | AsyncAwtrixClient, blink_ms: int, fade_ms: int
) -> None:
    await resolve(
        clock.indicators.set(1, color=_TEAL, blink_ms=blink_ms, fade_ms=fade_ms)
    )

    assert await _indicator(clock, 1) == IndicatorState(
        on=True, color=_TEAL, blink_ms=blink_ms, fade_ms=fade_ms
    )


async def test_indicator_is_cleared(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.indicators.set(2, color=_TEAL, blink_ms=500, fade_ms=900))
    assert await _indicator(clock, 2) != _CLEARED

    await resolve(clock.indicators.clear(2))
    assert await _indicator(clock, 2) == _CLEARED

    # An indicator that is clear already can be cleared again.
    await resolve(clock.indicators.clear(2))
    assert await _indicator(clock, 2) == _CLEARED


async def test_clock_turns_a_time_out_of_range_into_zero(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    await resolve(clock.indicators.set(1, blink_ms=500, fade_ms=900))

    body = {"blinkMs": 65536, "fadeMs": -1}
    await resolve(clock._send(_request("PUT", 1, body)))

    assert await _indicator(clock, 1) == _CLEARED


async def test_empty_body_is_refused(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock._send(_request("PUT", 1, {})))

    assert caught.value.code == "validationFailed"


@pytest.mark.parametrize(
    ("method", "body"), [("PUT", {"blinkMs": 500}), ("DELETE", UNSET)]
)
async def test_other_indicator_is_not_found(
    clock: AwtrixClient | AsyncAwtrixClient, method: str, body: object
) -> None:
    with pytest.raises(NotFoundError) as caught:
        await resolve(clock._send(_request(method, 4, body)))

    assert caught.value.code == "notFound"
