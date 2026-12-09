"""Tests of the settings of the clock against awtrix-linux.

The tests read the settings with ``settings.get()`` and change them with
``settings.update()``, on both clients. Everything they show about the clock is
observed on awtrix-linux, not seen on a clock, and so is marked: which keys the
clock sends, in which types and within which ranges depends on the clock and its
firmware. A key that the upstream documentation lists for one platform only was
sent by awtrix-linux too, so no test asserts that a key is absent.

Several tests write, and each is marked ``WRITE``. The settings are global and
persist, so an autouse fixture takes the raw bytes of the answer before every
test and writes them back afterwards with a raw ``PATCH``, in a ``finally``, and
the restore is awaited. It then asserts that the raw bytes are the ones from
before. awtrix-linux accepted the whole raw answer back as the body of a
``PATCH`` and then answered with the same bytes as before, also with all keys at
other values. The raw route is the witness of what a change did: the tests read
it next to the typed answer. The tests of the built-in apps, which share the
settings, are in ``test_builtin_config.py``. The tests run one after the other.

No test provokes the answer 403 of the setup mode, as the harness cannot put the
program in that mode, and none raises ``NotPersistedError``: with a data folder
that could not be written to, awtrix-linux answered 200 all the same, and the
answer "applied, not saved yet" was not seen on this route.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ClockFace,
    Color,
    DateOrder,
    DateSeparator,
    DateYearMode,
    Drawing,
    Hsv,
    InvalidValueError,
    MusicSource,
    NotFoundError,
    PushedApp,
    Screen,
    Scroll,
    Settings,
    SettingsUpdate,
    TimeSeparatorMode,
    TransitionDirection,
    WeekdayBarUpdate,
)
from awtrixng._requests.base import Operation
from tests.answers import SETTINGS_LINUX
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/settings"
_DAYS = {
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
}
# The words that the upstream documentation gives for the fields that have a set
# of them.
_WORDS = {
    "transition_direction": {"normal", "reverse"},
    "time_separator_mode": {"steady", "blink", "pulse"},
    "date_order": {"dayMonthYear", "monthDayYear", "yearMonthDay"},
    "date_separator": {"dot", "slash", "dash"},
    "date_year_mode": {"none", "twoDigit", "fourDigit"},
    "music_source": {"auto", "playback", "microphone"},
    "clock_face": {"sheet", "ring", "flap", "month", "big"},
}
_BARS = ("weekday_bar", "date_weekday_bar")


def _raw(method: str, body: object = None) -> Operation[bytes]:
    """Return a request to the route of the settings, answered with its bytes."""
    return Operation(
        method=method,
        path=_PATH,
        json_body=body,
        parse=lambda status, headers, content: content,
    )


async def _raw_bytes(clock: _Clock) -> bytes:
    return await resolve(clock._send(_raw("GET")))


async def _raw_settings(clock: _Clock) -> dict[str, Any]:
    answer: dict[str, Any] = json.loads(await _raw_bytes(clock))
    return answer


async def _raw_patch(clock: _Clock, body: object) -> bytes:
    return await resolve(clock._send(_raw("PATCH", body)))


@pytest.fixture(autouse=True)
async def _settings_restored(clock: _Clock) -> AsyncIterator[None]:
    """Write the settings back after a test, and fail if they are not back."""
    before = await _raw_bytes(clock)
    try:
        yield
    finally:
        await _raw_patch(clock, json.loads(before))
        assert await _raw_bytes(clock) == before


async def test_the_settings_are_read_as_a_model(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    settings = await resolve(clock.settings.get())

    assert type(settings) is Settings
    assert unknown_fields(settings) == []
    assert settings.model_extra == {}
    assert settings.scroll is not None
    assert settings.weekday_bar is not None
    assert settings.date_weekday_bar is not None


async def test_the_clock_sends_the_keys_that_were_seen_before(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: all 46 keys of the
    # specification, the ones of one platform only included.
    raw = await _raw_settings(clock)

    assert len(raw) == 46
    assert set(raw) == set(SETTINGS_LINUX)
    settings = await resolve(clock.settings.get())
    assert settings.model_fields_set == {
        name
        for name, field in Settings.model_fields.items()
        if (field.validation_alias or field.alias) in raw
    }
    assert len(settings.model_fields_set) == 46


async def test_scroll_and_both_weekday_bars_are_complete(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    settings = await resolve(clock.settings.get())

    assert settings.scroll is not None
    assert len(settings.scroll.model_fields_set) == 7
    assert all(
        getattr(settings.scroll, n) is not None
        for n in settings.scroll.model_fields_set
    )
    for name in _BARS:
        bar = getattr(settings, name)
        assert len(bar.model_fields_set) == 7, name
        assert bar.show is not None
        assert bar.start_on_monday is not None
        assert bar.weekend_days is not None
        assert all(isinstance(day, str) and day in _DAYS for day in bar.weekend_days)
        assert len(set(bar.weekend_days)) == len(bar.weekend_days)
        for color in ("active", "inactive", "weekend_active", "weekend_inactive"):
            assert isinstance(getattr(bar, f"{color}_color"), Color), (name, color)


async def test_every_value_has_the_documented_type_and_range(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    settings = await resolve(clock.settings.get())
    capabilities = await resolve(clock.device.capabilities())

    for name in (
        "auto_brightness",
        "uppercase",
        "enlarge_apps",
        "auto_transition",
        "calendar_animation",
        "time_24h",
        "time_leading_zero",
        "time_show_seconds",
        "time_show_am_pm",
        "date_show_weekday",
        "date_month_names",
        "use_celsius",
        "boot_sound",
        "block_navigation",
    ):
        assert type(getattr(settings, name)) is bool, name
    ranges = {
        "brightness": (0, 255),
        "saturation": (0, 100),
        "volume": (0, 100),
        "radio_volume": (0, 100),
        "app_volume": (0, 100),
        "alert_volume": (0, 100),
        "time_mode": (0, 6),
        "app_duration_ms": (0, None),
        "transition_duration_ms": (0, 2147483647),
    }
    for name, (low, high) in ranges.items():
        value = getattr(settings, name)
        assert type(value) is int, name
        assert value >= low, name
        if high is not None:
            assert value <= high, name
    assert type(settings.gamma) is float
    assert settings.gamma > 0
    assert settings.text_color is not None
    assert isinstance(settings.text_color, Color)
    assert settings.transition_effect is not None
    assert capabilities.transitions
    assert settings.transition_effect in capabilities.transitions
    for name, words in _WORDS.items():
        assert getattr(settings, name) in words, name


async def test_the_model_agrees_with_the_raw_answer(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: nothing is dropped and
    # nothing is invented.
    raw = await _raw_settings(clock)
    settings = await resolve(clock.settings.get())

    dumped = settings.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert raw
    assert dumped == raw


async def test_a_color_that_is_not_set_is_null_and_none(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: colors that are not set are
    # sent as null, so the key is set and the value is None.
    raw = await _raw_settings(clock)
    settings = await resolve(clock.settings.get())
    nulls = {key for key, value in raw.items() if value is None}

    assert nulls
    assert nulls <= {
        "timeColor",
        "dateColor",
        "humidityColor",
        "temperatureColor",
        "batteryColor",
        "colorCorrection",
        "colorTint",
    }
    matched = 0
    for name, field in Settings.model_fields.items():
        if (field.validation_alias or field.alias) in nulls:
            assert getattr(settings, name) is None, name
            assert name in settings.model_fields_set, name
            matched += 1
    assert matched == len(nulls)


async def test_auto_transition_is_read_as_the_raw_answer_has_it(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    raw = await _raw_settings(clock)
    settings = await resolve(clock.settings.get())

    assert isinstance(raw["autoTransition"], bool)
    assert settings.auto_transition is raw["autoTransition"]


async def test_two_reads_give_the_same_settings(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    first = await resolve(clock.settings.get())
    second = await resolve(clock.settings.get())

    assert first == second
    assert first is not second
    assert first.scroll is not second.scroll
    assert await _raw_bytes(clock) == await _raw_bytes(clock)


async def _update(clock: _Clock, update: SettingsUpdate) -> Settings:
    return await resolve(clock.settings.update(update))


async def test_write_the_settings_that_were_read_can_be_sent_back(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: get, to_update and
    # update leave the raw bytes as they were, and the answer is what a fresh
    # read gives.
    before = await _raw_bytes(clock)

    settings = await resolve(clock.settings.get())
    answer = await _update(clock, settings.to_update())

    assert await _raw_bytes(clock) == before
    assert answer == await resolve(clock.settings.get())
    assert answer == settings


async def test_write_a_switch_is_changed_with_update(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock. The raw route is the
    # witness: the answer, the raw settings and the dump of the model agree, and
    # only this key changed.
    before = json.loads(await _raw_bytes(clock))
    flipped = not before["autoTransition"]

    answer = await _update(clock, SettingsUpdate(auto_transition=flipped))

    assert answer.auto_transition is flipped
    after = await _raw_settings(clock)
    assert after["autoTransition"] is flipped
    assert {k: v for k, v in after.items() if k != "autoTransition"} == {
        k: v for k, v in before.items() if k != "autoTransition"
    }
    assert answer.model_dump(mode="json", by_alias=True, exclude_unset=True) == after


async def test_write_colors_are_read_back_as_colors(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    answer = await _update(
        clock,
        SettingsUpdate(
            text_color=Color(1, 2, 3),
            calendar_header_color=Hsv(0, 100, 100),
            calendar_text_color="#0f0",
            calendar_body_color=0x102030,
            color_tint="#000000",
        ),
    )

    assert answer.text_color == Color(1, 2, 3)
    assert answer.calendar_header_color == Color(255, 0, 0)
    assert answer.calendar_text_color == Color(0, 255, 0)
    assert answer.calendar_body_color == Color(0x10, 0x20, 0x30)
    assert answer.color_tint == Color(0, 0, 0)
    raw = await _raw_settings(clock)
    assert raw["textColor"] == "#010203"
    assert raw["colorTint"] == "#000000"


async def test_write_a_nullable_color_is_set_and_cleared(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    set_to = await _update(clock, SettingsUpdate(time_color=Color(1, 2, 3)))
    assert set_to.time_color == Color(1, 2, 3)

    cleared = await _update(clock, SettingsUpdate(time_color=None))

    assert cleared.time_color is None
    assert "time_color" in cleared.model_fields_set
    assert (await _raw_settings(clock))["timeColor"] is None
    assert (await resolve(clock.settings.get())).time_color is None


async def test_write_a_scroll_word_and_a_partial_scroll_merge(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    before = await resolve(clock.settings.get())
    assert before.scroll is not None

    by_word = await _update(clock, SettingsUpdate(scroll="loop"))
    assert by_word.scroll is not None
    assert by_word.scroll.mode == "loop"
    assert by_word.scroll.speed == before.scroll.speed

    partial = await _update(clock, SettingsUpdate(scroll=Scroll(gap=3, hold_ms=250)))
    assert partial.scroll is not None
    assert (partial.scroll.mode, partial.scroll.gap, partial.scroll.hold_ms) == (
        "loop",
        3,
        250,
    )
    assert partial.scroll.direction == before.scroll.direction
    assert partial.scroll.speed == before.scroll.speed


async def test_write_a_partial_weekday_bar_keeps_the_other_members(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    before = await resolve(clock.settings.get())
    assert before.date_weekday_bar is not None

    answer = await _update(
        clock,
        SettingsUpdate(
            date_weekday_bar=WeekdayBarUpdate(active_color="#112233", show=False)
        ),
    )

    assert answer.date_weekday_bar is not None
    assert answer.date_weekday_bar.active_color == Color(0x11, 0x22, 0x33)
    assert answer.date_weekday_bar.show is False
    assert answer.date_weekday_bar.weekend_days == before.date_weekday_bar.weekend_days
    assert (
        answer.date_weekday_bar.inactive_color == before.date_weekday_bar.inactive_color
    )


async def test_write_the_weekend_days_come_back_in_the_order_of_the_week(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    answer = await _update(
        clock,
        SettingsUpdate(
            date_weekday_bar=WeekdayBarUpdate(weekend_days=["friday", "monday"])
        ),
    )
    assert answer.date_weekday_bar is not None
    assert answer.date_weekday_bar.weekend_days == ["monday", "friday"]

    none = await _update(
        clock, SettingsUpdate(date_weekday_bar=WeekdayBarUpdate(weekend_days=[]))
    )
    assert none.date_weekday_bar is not None
    assert none.date_weekday_bar.weekend_days == []


async def test_write_the_weekday_bar_sets_the_bar_of_the_date_app_too(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: the members that
    # weekday_bar sets were set in date_weekday_bar as well, and a change of
    # date_weekday_bar alone left weekday_bar as it was.
    # The Date bar starts as shown and the Time bar is set to hidden, so the
    # test cannot pass without the side effect.
    start = await _update(
        clock, SettingsUpdate(date_weekday_bar=WeekdayBarUpdate(show=True))
    )
    assert start.date_weekday_bar is not None
    assert start.date_weekday_bar.show is True

    both = await _update(
        clock, SettingsUpdate(weekday_bar=WeekdayBarUpdate(show=False))
    )
    assert both.weekday_bar is not None
    assert both.date_weekday_bar is not None
    assert both.weekday_bar.show is False
    assert both.date_weekday_bar.show is False

    alone = await _update(
        clock,
        SettingsUpdate(
            date_weekday_bar=WeekdayBarUpdate(active_color=Color(9, 8, 7)),
        ),
    )
    assert alone.date_weekday_bar is not None
    assert alone.weekday_bar == both.weekday_bar
    assert alone.date_weekday_bar.active_color == Color(9, 8, 7)


@pytest.mark.parametrize("order", ["bar_first", "date_first"])
async def test_write_the_date_bar_keeps_its_own_values_when_both_orders_are_sent_raw(
    clock: _Clock, order: str
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock. The library sends
    # weekdayBar first; the other order is sent raw.
    bar = {"show": False, "activeColor": "#111111"}
    date = {"show": True, "activeColor": "#222222"}
    body = (
        {"weekdayBar": bar, "dateWeekdayBar": date}
        if order == "bar_first"
        else {"dateWeekdayBar": date, "weekdayBar": bar}
    )

    await _raw_patch(clock, body)

    raw = await _raw_settings(clock)
    assert raw["weekdayBar"]["show"] is False
    assert raw["weekdayBar"]["activeColor"] == "#111111"
    assert raw["dateWeekdayBar"]["show"] is True
    assert raw["dateWeekdayBar"]["activeColor"] == "#222222"


_LITERAL_WORDS = [
    (name, word)
    for name, alias in {
        "transition_direction": TransitionDirection,
        "time_separator_mode": TimeSeparatorMode,
        "date_order": DateOrder,
        "date_separator": DateSeparator,
        "date_year_mode": DateYearMode,
        "clock_face": ClockFace,
        "music_source": MusicSource,
    }.items()
    for word in get_args(alias)
]


@pytest.mark.parametrize(("name", "word"), _LITERAL_WORDS)
async def test_write_every_word_of_the_literal_types_is_accepted(
    clock: _Clock, name: str, word: str
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    values: dict[str, Any] = {name: word}
    answer = await _update(clock, SettingsUpdate(**values))

    assert getattr(answer, name) == word
    assert getattr(await resolve(clock.settings.get()), name) == word


async def test_write_the_highest_time_mode_is_accepted(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: 6 was accepted and
    # read back, and 7 was refused with 422 (see the test of refused values).
    answer = await _update(clock, SettingsUpdate(time_mode=6))

    assert answer.time_mode == 6
    assert (await _raw_settings(clock))["timeMode"] == 6


async def test_write_every_transition_of_the_capabilities_is_accepted(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: all 22 names.
    names = (await resolve(clock.device.capabilities())).transitions

    assert names is not None
    assert len(names) == 22
    for name in names:
        answer = await _update(clock, SettingsUpdate(transition_effect=name))
        assert answer.transition_effect == name


@pytest.mark.parametrize(
    ("update", "field"),
    [
        (SettingsUpdate(time_mode=7), "timeMode"),
        (SettingsUpdate(brightness=256), "brightness"),
        (SettingsUpdate(brightness=-1), "brightness"),
        (SettingsUpdate(saturation=101), "saturation"),
        (SettingsUpdate(volume=101), "volume"),
        (SettingsUpdate(gamma=0), "gamma"),
        (SettingsUpdate(transition_effect="nope"), "transitionEffect"),
        (SettingsUpdate(app_duration_ms=-1), "appDurationMs"),
        (SettingsUpdate(transition_duration_ms=2**31), "transitionDurationMs"),
        (SettingsUpdate(scroll=Scroll(speed=-1)), "scroll.speed"),
    ],
)
async def test_the_clock_refuses_what_the_library_does_not_check(
    clock: _Clock, update: SettingsUpdate, field: str
) -> None:
    # The clock changes nothing. Observed on awtrix-linux, not seen on a clock.
    before = await _raw_bytes(clock)

    with pytest.raises(InvalidValueError) as error:
        await _update(clock, update)

    assert error.value.status == 422
    assert error.value.field == field
    assert await _raw_bytes(clock) == before


async def test_a_valid_key_next_to_a_refused_one_changes_nothing(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: all or nothing, and the
    # first wrong key in the order of the body is named.
    before = await _raw_bytes(clock)
    update = SettingsUpdate(saturation=33, time_mode=7, brightness=256, uppercase=False)

    with pytest.raises(InvalidValueError) as error:
        await _update(clock, update)

    assert error.value.field == "brightness"
    assert await _raw_bytes(clock) == before


async def test_the_clock_accepts_another_case_for_a_word_and_the_library_does_not(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: the raw route takes
    # any case and stores the canonical spelling, but not for the words of
    # scroll. The library sends the canonical spelling only.
    await _raw_patch(clock, {"timeSeparatorMode": "BLINK", "dateOrder": "yearmonthday"})

    raw = await _raw_settings(clock)
    assert raw["timeSeparatorMode"] == "blink"
    assert raw["dateOrder"] == "yearMonthDay"
    with pytest.raises(ValidationError):
        SettingsUpdate(time_separator_mode="BLINK")  # type: ignore[arg-type]
    with pytest.raises(InvalidValueError) as error:
        await _raw_patch(clock, {"scroll": "LOOP"})
    assert error.value.field == "scroll"


async def test_the_clock_alters_an_app_duration_beyond_int64_and_the_library_refuses_it(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: the answer is 200
    # and the stored number is not the one that was sent.
    await _raw_patch(clock, {"appDurationMs": 2**63 - 1})
    assert (await _raw_settings(clock))["appDurationMs"] == 2**63 - 1

    await _raw_patch(clock, {"appDurationMs": 2**63})

    assert (await _raw_settings(clock))["appDurationMs"] == 2**63 - 1
    with pytest.raises(ValidationError):
        SettingsUpdate(app_duration_ms=2**63)


@pytest.mark.parametrize("gamma", [3.4028235677973366e38, 3.5e38, 1e39])
async def test_the_clock_loses_a_gamma_beyond_float32_and_the_library_refuses_it(
    clock: _Clock, gamma: float
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: the answer is 200
    # and the gamma reads back as null.
    await _raw_patch(clock, {"gamma": 3.4028234663852886e38})
    assert (await _raw_settings(clock))["gamma"] == pytest.approx(3.4028234663852886e38)

    await _raw_patch(clock, {"gamma": gamma})

    assert (await _raw_settings(clock))["gamma"] is None
    with pytest.raises(ValidationError):
        SettingsUpdate(gamma=gamma)


async def test_the_clock_wraps_a_scroll_number_beyond_int32_and_the_library_refuses_it(
    clock: _Clock,
) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock.
    await _raw_patch(clock, {"scroll": {"speed": 2**32 + 5}})

    assert (await _raw_settings(clock))["scroll"]["speed"] == 5
    with pytest.raises(ValidationError):
        Scroll(speed=2**32 + 5)


async def test_the_clock_takes_null_for_scroll_and_the_bars_as_nothing(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: the answer is 200 and
    # nothing changes. The library cannot send null for them.
    before = await _raw_bytes(clock)

    await _raw_patch(
        clock, {"scroll": None, "weekdayBar": None, "dateWeekdayBar": None}
    )

    assert await _raw_bytes(clock) == before
    with pytest.raises(ValidationError):
        SettingsUpdate(scroll=None)
    with pytest.raises(ValidationError):
        SettingsUpdate(weekday_bar=None)


async def test_the_clock_takes_empty_objects_as_nothing_and_the_library_refuses_them(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _raw_bytes(clock)

    await _raw_patch(clock, {})
    await _raw_patch(clock, {"scroll": {}, "weekdayBar": {}})

    assert await _raw_bytes(clock) == before
    for update in (
        SettingsUpdate(),
        SettingsUpdate(scroll=Scroll()),
        SettingsUpdate(weekday_bar=WeekdayBarUpdate()),
    ):
        with pytest.raises(ValueError, match="sets nothing"):
            await _update(clock, update)


_BLUE = Color(0, 0, 255)
_GREEN = Color(0, 255, 0)
_RED = Color(255, 0, 0)
_Q17_APP = "q17-enlarge-apps"


async def _wait_for_screen(
    clock: _Clock, wanted: Callable[[Screen], bool], what: str
) -> Screen:
    end = time.monotonic() + 8.0
    while True:
        screen = await resolve(clock.display.screen())
        if wanted(screen):
            return screen
        if time.monotonic() > end:
            pytest.fail(f"the screen did not show {what}")
        await asyncio.sleep(0.2)


async def test_write_enlarge_apps_changes_the_grid_of_a_drawing(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock: with enlarge_apps
    # on, which was the default, a pixel at (10, 2) was a block of 2 by 2 at
    # columns 20 and 21 and rows 4 and 5, and a pixel at (30, 2) was outside
    # the grid of 26 by 8. With it off, every pixel was one pixel of the display
    # of 52 by 16. An app that was pushed before the change was drawn in the new
    # way without a new push.
    drawing = Drawing().pixel(10, 2, _GREEN).pixel(30, 2, _RED)
    apps_before = [entry.name for entry in await resolve(clock.apps.list())]
    try:
        await _update(clock, SettingsUpdate(auto_transition=False, enlarge_apps=True))
        await resolve(clock.apps.push(_Q17_APP, PushedApp(draw=drawing)))
        await resolve(clock.apps.show(_Q17_APP))

        enlarged = await _wait_for_screen(
            clock,
            lambda s: all(s.pixel(x, y) == _GREEN for x in (20, 21) for y in (4, 5)),
            "the enlarged pixel",
        )
        assert enlarged.pixel(30, 2) != _RED
        assert _RED not in set(enlarged.rows()[2])

        await _update(clock, SettingsUpdate(enlarge_apps=False))
        single = await _wait_for_screen(
            clock,
            lambda s: s.pixel(10, 2) == _GREEN and s.pixel(30, 2) == _RED,
            "the single pixels",
        )
        assert single.pixel(20, 4) != _GREEN
    finally:
        with suppress(NotFoundError):
            await resolve(clock.apps.delete(_Q17_APP))

    assert [entry.name for entry in await resolve(clock.apps.list())] == apps_before
