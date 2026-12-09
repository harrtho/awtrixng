"""Tests for Settings.to_update, which turns read settings into an update."""

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from awtrixng import (
    Color,
    Scroll,
    ScrollSettings,
    Settings,
    SettingsUpdate,
    WeekdayBar,
    WeekdayBarUpdate,
)
from awtrixng.models.base import _wire_dump
from tests.answers import SETTINGS_E, SETTINGS_LINUX, SETTINGS_T
from tests.test_settings_models import _WIRE_NAMES

_ANSWERS = [SETTINGS_E, SETTINGS_T, SETTINGS_LINUX]
_IDS = ["esp32", "tc002", "linux"]
_NULLABLE_COLORS = [
    "timeColor",
    "dateColor",
    "temperatureColor",
    "humidityColor",
    "batteryColor",
    "colorCorrection",
    "colorTint",
]
# The names in Python of the keys, which the errors use.
_PYTHON_NAMES = {
    wire: name
    for names in (
        _WIRE_NAMES[Settings],
        _WIRE_NAMES[WeekdayBar],
        _WIRE_NAMES[ScrollSettings],
    )
    for name, wire in names.items()
}


def _parse(answer: dict[str, Any]) -> Settings:
    return Settings.model_validate(copy.deepcopy(answer))


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_the_update_holds_exactly_the_keys_that_were_received(
    answer: dict[str, Any],
) -> None:
    update = _parse(answer).to_update()

    assert _wire_dump(update) == answer


def test_the_linux_answer_has_nested_objects_and_null_colors() -> None:
    update = _parse(SETTINGS_LINUX).to_update()
    dumped = _wire_dump(update)

    assert isinstance(update.scroll, Scroll)
    assert isinstance(update.weekday_bar, WeekdayBarUpdate)
    assert isinstance(update.date_weekday_bar, WeekdayBarUpdate)
    assert dumped["scroll"] == SETTINGS_LINUX["scroll"]
    assert dumped["weekdayBar"] == SETTINGS_LINUX["weekdayBar"]
    assert dumped["dateWeekdayBar"] == SETTINGS_LINUX["dateWeekdayBar"]
    assert dumped["time24h"] is SETTINGS_LINUX["time24h"]
    assert "timeColor" in dumped
    assert dumped["timeColor"] is None


@pytest.mark.parametrize("key", _NULLABLE_COLORS)
def test_a_color_that_was_null_is_set_to_none(key: str) -> None:
    answer = copy.deepcopy(SETTINGS_LINUX)
    answer[key] = None

    update = _parse(answer).to_update()

    assert key in _wire_dump(update)
    assert _wire_dump(update)[key] is None
    assert [name for name in update.model_fields_set if getattr(update, name) is None]


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_keys_that_were_not_received_stay_unset(answer: dict[str, Any]) -> None:
    partial = {key: answer[key] for key in ("brightness", "textColor", "uppercase")}

    update = _parse(partial).to_update()

    assert _wire_dump(update) == partial
    assert len(update.model_fields_set) == 3


def test_empty_settings_make_an_empty_update() -> None:
    update = Settings().to_update()

    assert isinstance(update, SettingsUpdate)
    assert update.model_fields_set == set()
    assert _wire_dump(update) == {}
    assert _wire_dump(Settings.model_validate({}).to_update()) == {}


def test_unknown_keys_are_dropped_on_all_levels() -> None:
    answer = copy.deepcopy(SETTINGS_LINUX)
    answer["surprise"] = 1
    answer["scroll"]["surprise"] = 2
    answer["weekdayBar"]["surprise"] = 3
    answer["dateWeekdayBar"]["surprise"] = 4
    settings = _parse(answer)
    assert settings.model_extra == {"surprise": 1}

    update = settings.to_update()

    assert _wire_dump(update) == SETTINGS_LINUX
    assert "surprise" not in repr(update)


def test_nested_objects_that_hold_no_known_member_are_dropped() -> None:
    answer = {
        "brightness": 5,
        "scroll": {"surprise": 1},
        "weekdayBar": {},
        "dateWeekdayBar": {"unknownMember": True},
    }

    update = _parse(answer).to_update()

    assert _wire_dump(update) == {"brightness": 5}
    assert "scroll" not in update.model_fields_set
    assert "weekday_bar" not in update.model_fields_set
    assert "date_weekday_bar" not in update.model_fields_set


def test_nested_objects_keep_only_the_members_that_were_received() -> None:
    answer = {
        "scroll": {"mode": "loop", "speed": 20},
        "weekdayBar": {"show": False},
        "dateWeekdayBar": {"weekendDays": []},
    }

    update = _parse(answer).to_update()

    assert _wire_dump(update) == answer


@pytest.mark.parametrize("key", ["scroll", "weekdayBar", "dateWeekdayBar"])
def test_a_null_object_is_refused_with_its_name(key: str) -> None:
    settings = _parse({key: None})

    with pytest.raises(ValueError, match=_PYTHON_NAMES[key]):
        settings.to_update()


@pytest.mark.parametrize(
    "key",
    [
        "autoBrightness",
        "brightness",
        "saturation",
        "gamma",
        "textColor",
        "uppercase",
        "appDurationMs",
        "transitionEffect",
        "transitionDirection",
        "timeMode",
        "clockFace",
        "calendarHeaderColor",
        "time24h",
        "dateOrder",
        "useCelsius",
        "volume",
        "musicSource",
        "blockNavigation",
    ],
)
def test_a_null_for_a_field_that_cannot_be_null_is_refused_with_its_name(
    key: str,
) -> None:
    settings = _parse({key: None})

    with pytest.raises(ValueError, match=_PYTHON_NAMES[key]) as error:
        settings.to_update()

    assert not isinstance(error.value, ValidationError)


@pytest.mark.parametrize(
    "path",
    [
        ("scroll", "mode"),
        ("scroll", "speed"),
        ("weekdayBar", "show"),
        ("weekdayBar", "weekendDays"),
        ("weekdayBar", "activeColor"),
        ("dateWeekdayBar", "startOnMonday"),
    ],
)
def test_a_null_member_is_refused_with_its_path(path: tuple[str, str]) -> None:
    settings = _parse({path[0]: {path[1]: None}})

    name = f"{_PYTHON_NAMES[path[0]]}.{_PYTHON_NAMES[path[1]]}"
    with pytest.raises(ValueError, match=name):
        settings.to_update()


@pytest.mark.parametrize(
    ("answer", "field", "secret"),
    [
        ({"dateOrder": "newWordOfAFirmware"}, "date_order", "newWordOfAFirmware"),
        ({"clockFace": "hologram"}, "clock_face", "hologram"),
        ({"scroll": {"mode": "spiral"}}, "scroll", "spiral"),
        ({"scroll": {"entry": "edge"}}, "entry", "edge"),
        ({"weekdayBar": {"weekendDays": ["someday"]}}, "weekend_days", "someday"),
        ({"appDurationMs": 2**64}, "app_duration_ms", str(2**64)),
        ({"gamma": 1e39}, "gamma", "1e+39"),
    ],
)
def test_a_value_that_the_update_refuses_raises_with_the_field_and_not_the_value(
    answer: dict[str, Any], field: str, secret: str
) -> None:
    settings = _parse(answer)

    with pytest.raises(ValidationError) as error:
        settings.to_update()

    assert field in str(error.value)
    assert secret not in str(error.value)


def test_the_settings_are_not_changed() -> None:
    answer = copy.deepcopy(SETTINGS_LINUX)
    answer["surprise"] = {"deep": [1]}
    settings = _parse(answer)
    before = settings.model_dump()
    fields_set = set(settings.model_fields_set)

    update = settings.to_update()
    update.brightness = 1
    update.scroll = Scroll(mode="bounce")
    assert update.weekday_bar is not None
    update.weekday_bar.show = False

    assert settings.model_dump() == before
    assert settings.model_fields_set == fields_set
    assert settings.brightness == SETTINGS_LINUX["brightness"]


def test_every_call_returns_a_new_update() -> None:
    settings = _parse(SETTINGS_LINUX)

    first = settings.to_update()
    second = settings.to_update()

    assert first is not second
    assert first.weekday_bar is not second.weekday_bar
    assert first.scroll is not second.scroll
    assert first == second


def test_the_weekend_days_are_a_copy() -> None:
    settings = _parse(SETTINGS_LINUX)
    update = settings.to_update()
    assert update.weekday_bar is not None
    assert update.weekday_bar.weekend_days is not None

    update.weekday_bar.weekend_days.append("monday")  # type: ignore[attr-defined]

    assert settings.weekday_bar is not None
    assert (
        settings.weekday_bar.weekend_days == SETTINGS_LINUX["weekdayBar"]["weekendDays"]
    )


def test_the_update_can_be_changed_and_sent() -> None:
    update = _parse(SETTINGS_LINUX).to_update()
    update.auto_transition = not SETTINGS_LINUX["autoTransition"]
    update.text_color = "#00FF00"

    dumped = _wire_dump(update)

    assert dumped["autoTransition"] is (not SETTINGS_LINUX["autoTransition"])
    assert dumped["textColor"] == "#00FF00"
    assert dumped["brightness"] == SETTINGS_LINUX["brightness"]


def test_the_colors_are_read_as_color_values_and_sent_as_hex() -> None:
    settings = _parse({"textColor": "#FF0000", "weekdayBar": {"activeColor": 255}})
    assert settings.text_color == Color(255, 0, 0)

    update = settings.to_update()

    assert update.text_color == Color(255, 0, 0)
    assert _wire_dump(update) == {
        "textColor": "#FF0000",
        "weekdayBar": {"activeColor": "#0000FF"},
    }


def test_gamma_is_a_float_when_the_clock_sent_a_whole_number() -> None:
    whole = _parse({"gamma": 1}).to_update()
    fraction = _parse({"gamma": 1.899999976}).to_update()

    assert _wire_dump(whole) == {"gamma": 1.0}
    assert _wire_dump(fraction) == {"gamma": pytest.approx(1.9)}
    assert _wire_dump(fraction)["gamma"] == 1.899999976
