"""Tests for the models of the settings of the clock."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    RequestModel,
    ResponseModel,
    ScrollSettings,
    Settings,
    WeekdayBar,
)
from tests.answers import SETTINGS_E, SETTINGS_LINUX, SETTINGS_T
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    ScrollSettings: {
        "mode": "mode",
        "direction": "direction",
        "entry": "entry",
        "when_fits": "whenFits",
        "speed": "speed",
        "gap": "gap",
        "hold_ms": "holdMs",
    },
    WeekdayBar: {
        "show": "show",
        "start_on_monday": "startOnMonday",
        "weekend_days": "weekendDays",
        "active_color": "activeColor",
        "inactive_color": "inactiveColor",
        "weekend_active_color": "weekendActiveColor",
        "weekend_inactive_color": "weekendInactiveColor",
    },
    Settings: {
        "auto_brightness": "autoBrightness",
        "brightness": "brightness",
        "saturation": "saturation",
        "gamma": "gamma",
        "color_correction": "colorCorrection",
        "color_tint": "colorTint",
        "text_color": "textColor",
        "uppercase": "uppercase",
        "scroll": "scroll",
        "enlarge_apps": "enlargeApps",
        "auto_transition": "autoTransition",
        "app_duration_ms": "appDurationMs",
        "transition_effect": "transitionEffect",
        "transition_direction": "transitionDirection",
        "transition_duration_ms": "transitionDurationMs",
        "time_mode": "timeMode",
        "clock_face": "clockFace",
        "time_color": "timeColor",
        "calendar_header_color": "calendarHeaderColor",
        "calendar_text_color": "calendarTextColor",
        "calendar_body_color": "calendarBodyColor",
        "calendar_animation": "calendarAnimation",
        "time_24h": "time24h",
        "time_leading_zero": "timeLeadingZero",
        "time_show_seconds": "timeShowSeconds",
        "time_show_am_pm": "timeShowAmPm",
        "time_separator_mode": "timeSeparatorMode",
        "date_order": "dateOrder",
        "date_separator": "dateSeparator",
        "date_year_mode": "dateYearMode",
        "date_show_weekday": "dateShowWeekday",
        "date_month_names": "dateMonthNames",
        "date_color": "dateColor",
        "weekday_bar": "weekdayBar",
        "date_weekday_bar": "dateWeekdayBar",
        "use_celsius": "useCelsius",
        "temperature_color": "temperatureColor",
        "humidity_color": "humidityColor",
        "battery_color": "batteryColor",
        "volume": "volume",
        "radio_volume": "radioVolume",
        "app_volume": "appVolume",
        "alert_volume": "alertVolume",
        "boot_sound": "bootSound",
        "music_source": "musicSource",
        "block_navigation": "blockNavigation",
    },
}
# The keys of section 4.5 of the feature specification, in its order, written out
# here so that this list is not a copy of the model.
_SPEC_KEYS = [
    "autoBrightness",
    "brightness",
    "saturation",
    "gamma",
    "colorCorrection",
    "colorTint",
    "textColor",
    "uppercase",
    "scroll",
    "enlargeApps",
    "autoTransition",
    "appDurationMs",
    "transitionEffect",
    "transitionDirection",
    "transitionDurationMs",
    "timeMode",
    "clockFace",
    "timeColor",
    "calendarHeaderColor",
    "calendarTextColor",
    "calendarBodyColor",
    "calendarAnimation",
    "time24h",
    "timeLeadingZero",
    "timeShowSeconds",
    "timeShowAmPm",
    "timeSeparatorMode",
    "dateOrder",
    "dateSeparator",
    "dateYearMode",
    "dateShowWeekday",
    "dateMonthNames",
    "dateColor",
    "weekdayBar",
    "dateWeekdayBar",
    "useCelsius",
    "temperatureColor",
    "humidityColor",
    "batteryColor",
    "volume",
    "radioVolume",
    "appVolume",
    "alertVolume",
    "bootSound",
    "musicSource",
    "blockNavigation",
]
_ANSWERS = [SETTINGS_E, SETTINGS_T, SETTINGS_LINUX]
_IDS = ["esp32", "tc002", "linux"]
_COLORS = [
    name
    for name, field in Settings.model_fields.items()
    if field.annotation == Color | None
]


def _parse(answer: dict[str, Any]) -> Settings:
    return Settings.model_validate_json(json.dumps(answer))


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {
        name: field.validation_alias or field.alias
        for name, field in model.model_fields.items()
    }

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_dumped_names_are_the_wire_names(model: type[ResponseModel]) -> None:
    dumped = model.model_construct().model_dump(by_alias=True)

    assert set(dumped) == set(_WIRE_NAMES[model].values())


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_not_a_request_model(model: type[ResponseModel]) -> None:
    assert issubclass(model, ResponseModel)
    assert not issubclass(model, RequestModel)


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_an_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_a_dump_reads_back_the_same(answer: dict[str, Any]) -> None:
    settings = _parse(answer)
    dumped = settings.model_dump_json(by_alias=True, exclude_unset=True)

    assert Settings.model_validate_json(dumped) == settings
    assert json.loads(dumped) == answer


def test_the_model_has_the_keys_of_the_specification() -> None:
    aliases = [
        str(field.validation_alias or field.alias)
        for field in Settings.model_fields.values()
    ]

    assert len(_SPEC_KEYS) == 46
    assert len(set(_SPEC_KEYS)) == 46
    assert sorted(aliases) == sorted(_SPEC_KEYS)
    assert set(SETTINGS_LINUX) == set(_SPEC_KEYS)
    assert set(_WIRE_NAMES[Settings].values()) == set(_SPEC_KEYS)


def test_the_answers_hold_the_keys_of_their_platform() -> None:
    tc002_only = {"clockFace", "enlargeApps", "bootSound", "radioVolume"}

    assert not tc002_only & SETTINGS_E.keys()
    assert tc002_only <= SETTINGS_T.keys()
    assert "timeMode" not in SETTINGS_T
    assert "timeMode" in SETTINGS_E
    assert set(SETTINGS_LINUX) == set(_WIRE_NAMES[Settings].values())


def test_the_answer_of_awtrix_linux_has_its_values() -> None:
    settings = _parse(SETTINGS_LINUX)

    assert settings.auto_transition is False
    assert settings.brightness == 90
    assert settings.transition_effect == "Zoom"
    assert settings.time_24h is False
    assert settings.time_show_am_pm is True
    assert settings.app_duration_ms == 5200
    assert settings.transition_duration_ms == 450
    assert settings.text_color == Color(0x33, 0xCC, 0x99)
    assert settings.date_color == Color(0xAB, 0xCD, 0xEF)
    assert settings.scroll is not None
    assert settings.scroll.when_fits == "scroll"
    assert settings.scroll.hold_ms == 400
    assert settings.weekday_bar is not None
    assert settings.weekday_bar.weekend_days == ["monday", "friday"]
    assert settings.weekday_bar.show is False
    assert settings.date_weekday_bar is not None
    assert settings.date_weekday_bar.start_on_monday is False
    assert settings.date_weekday_bar.active_color == Color(0, 255, 0)
    assert settings.date_weekday_bar.weekend_inactive_color == Color(0x66, 0x66, 0x66)


def test_an_empty_answer_sends_nothing() -> None:
    settings = Settings.model_validate({})

    assert settings.model_fields_set == set()
    assert all(getattr(settings, name) is None for name in Settings.model_fields)
    assert unknown_fields(settings) == []


def test_a_key_that_was_not_sent_is_none_and_not_set() -> None:
    settings = Settings.model_validate({"autoTransition": True})

    assert settings.auto_transition is True
    assert settings.brightness is None
    assert settings.model_fields_set == {"auto_transition"}


@pytest.mark.parametrize("name", _COLORS)
def test_a_null_color_is_none_and_set(name: str) -> None:
    alias = _WIRE_NAMES[Settings][name]

    settings = Settings.model_validate({alias: None})

    assert getattr(settings, name) is None
    assert settings.model_fields_set == {name}


def test_the_color_fields_are_found() -> None:
    assert len(_COLORS) == 11
    assert {"text_color", "time_color", "color_tint"} <= set(_COLORS)


def test_a_bool_stays_a_bool_and_ints_stay_ints() -> None:
    settings = _parse(SETTINGS_LINUX)

    assert settings.auto_transition is False
    assert settings.uppercase is False
    assert type(settings.brightness) is int
    assert type(settings.app_duration_ms) is int
    assert type(settings.volume) is int
    assert type(settings.time_mode) is int


@pytest.mark.parametrize(
    ("sent", "expected"), [(2, 2.0), (1.9, 1.9), (1.899999976, 1.899999976)]
)
def test_gamma_is_a_float(sent: float, expected: float) -> None:
    settings = Settings.model_validate({"gamma": sent})

    assert type(settings.gamma) is float
    assert settings.gamma == expected


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("#FF0000", Color(255, 0, 0)),
        ("#ff0000", Color(255, 0, 0)),
        ("#F00", Color(255, 0, 0)),
    ],
)
def test_a_color_is_read_from_its_spellings(sent: str, expected: Color) -> None:
    settings = Settings.model_validate({"textColor": sent, "colorTint": sent})

    assert settings.text_color == expected
    assert settings.color_tint == expected


def test_the_bars_read_a_list_of_days_and_colors() -> None:
    bar = WeekdayBar.model_validate(
        {"weekendDays": ["sunday"], "activeColor": "#0A0B0C", "show": True}
    )

    assert bar.weekend_days == ["sunday"]
    assert bar.active_color == Color(10, 11, 12)
    assert bar.inactive_color is None
    assert bar.model_fields_set == {"weekend_days", "active_color", "show"}


def test_unknown_keys_are_kept_at_every_level() -> None:
    answer = {
        **SETTINGS_LINUX,
        "newKey": 1,
        "scroll": {**SETTINGS_LINUX["scroll"], "newScroll": "x"},
        "weekdayBar": {**SETTINGS_LINUX["weekdayBar"], "newBar": [1]},
        "dateWeekdayBar": {**SETTINGS_LINUX["dateWeekdayBar"], "newBar": None},
    }

    settings = _parse(answer)

    assert settings.model_extra == {"newKey": 1}
    assert settings.scroll is not None
    assert settings.scroll.model_extra == {"newScroll": "x"}
    assert settings.weekday_bar is not None
    assert settings.weekday_bar.model_extra == {"newBar": [1]}
    assert settings.date_weekday_bar is not None
    assert settings.date_weekday_bar.model_extra == {"newBar": None}
    assert unknown_fields(settings) == ["newKey", "newScroll", "newBar", "newBar"]


def test_unknown_words_of_enum_like_fields_are_kept_as_text() -> None:
    settings = Settings.model_validate(
        {
            "transitionEffect": "Spiral",
            "transitionDirection": "sideways",
            "timeSeparatorMode": "flash",
            "dateOrder": "other",
            "clockFace": "digital",
            "musicSource": "usb",
            "scroll": {"mode": "bounce", "whenFits": "never"},
        }
    )

    assert settings.transition_effect == "Spiral"
    assert settings.transition_direction == "sideways"
    assert settings.time_separator_mode == "flash"
    assert settings.date_order == "other"
    assert settings.clock_face == "digital"
    assert settings.music_source == "usb"
    assert settings.scroll is not None
    assert settings.scroll.mode == "bounce"
    assert settings.scroll.when_fits == "never"


def test_the_python_name_of_time24h_is_accepted_too() -> None:
    settings = Settings.model_validate({"time_24h": False})

    assert settings.time_24h is False
    assert settings.model_dump(by_alias=True, exclude_unset=True) == {"time24h": False}


@pytest.mark.parametrize(
    ("answer", "sent"),
    [
        ({"brightness": "plainly-wrong"}, "plainly-wrong"),
        ({"autoTransition": "perhaps-not"}, "perhaps-not"),
        ({"textColor": "notacolor"}, "notacolor"),
        ({"timeColor": [1, 2, 3]}, "[1, 2, 3]"),
        ({"weekdayBar": []}, "[]"),
        ({"scroll": "loopy"}, "loopy"),
        ({"weekdayBar": {"weekendDays": "sundayish"}}, "sundayish"),
        ({"appDurationMs": "soonish"}, "soonish"),
    ],
)
def test_an_invalid_value_is_refused_without_showing_it(
    answer: dict[str, Any], sent: str
) -> None:
    with pytest.raises(ValidationError) as raised:
        Settings.model_validate(answer)

    assert "input_value" not in str(raised.value)
    assert sent not in str(raised.value)
    assert raised.value.errors()
    for error in raised.value.errors():
        assert sent not in error["msg"]
