"""Tests of the settings of the clock against awtrix-linux.

The tests read the settings with ``settings.get()`` on both clients. Everything
they show about the clock is observed on awtrix-linux, not seen on a clock, and
so is marked: which keys the clock sends, in which types and within which
ranges depends on the clock and its firmware. A key that the upstream
documentation lists for one platform only was sent by awtrix-linux too, so no
test asserts that a key is absent.

One test writes, and it is marked: it changes ``autoTransition`` with a raw
``PATCH``, as ``settings.update`` does not exist yet. The restore was shown to
be exact beforehand: awtrix-linux accepted the whole raw answer back as the body
of a ``PATCH`` and then answered with the same bytes as before. The test
restores in a ``finally`` and compares the raw bytes before and after. The
settings are global and persist, so an autouse fixture does the same comparison
for every test of this module and fails a test that leaves them changed. The
tests of the built-in apps, which share the settings, are in
``test_builtin_config.py``. The tests run one after the other.

No test provokes the answer 403 of the setup mode, as the harness cannot put the
program in that mode.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, Color, Settings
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


@pytest.fixture(autouse=True)
async def _settings_unchanged(clock: _Clock) -> AsyncIterator[bytes]:
    """Fail a test that leaves the settings other than it found them."""
    before = await _raw_bytes(clock)
    yield before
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


async def test_write_auto_transition_is_changed_and_restored(clock: _Clock) -> None:
    # WRITE. Observed on awtrix-linux, not seen on a clock. The change goes
    # through the raw route, as settings.update does not exist yet. The
    # snapshot is written back in a finally, and the raw bytes must equal what
    # they were.
    before = await _raw_bytes(clock)
    snapshot = json.loads(before)
    flipped = not snapshot["autoTransition"]
    try:
        await resolve(clock._send(_raw("PATCH", {"autoTransition": flipped})))

        settings = await resolve(clock.settings.get())
        assert settings.auto_transition is flipped
        other = json.loads(await _raw_bytes(clock))
        assert other["autoTransition"] is flipped
        assert {k: v for k, v in other.items() if k != "autoTransition"} == {
            k: v for k, v in snapshot.items() if k != "autoTransition"
        }
    finally:
        await resolve(clock._send(_raw("PATCH", snapshot)))

    assert await _raw_bytes(clock) == before
    restored = await resolve(clock.settings.get())
    assert restored.auto_transition is snapshot["autoTransition"]
