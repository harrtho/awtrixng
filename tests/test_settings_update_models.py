"""Tests for the models that change the settings of the clock."""

import json
from datetime import timedelta
from typing import Any, get_args

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    ClockFace,
    Color,
    DateOrder,
    DateSeparator,
    DateYearMode,
    Hsv,
    MusicSource,
    RequestModel,
    Scroll,
    Settings,
    SettingsUpdate,
    TimeSeparatorMode,
    TransitionDirection,
    WeekdayBar,
    WeekdayBarUpdate,
    WeekendDay,
)
from awtrixng.models.base import _wire_dump
from tests.test_settings_models import _WIRE_NAMES

_SETTINGS_NAMES = _WIRE_NAMES[Settings]
_BAR_NAMES = _WIRE_NAMES[WeekdayBar]

_NULLABLE_COLORS = [
    "time_color",
    "date_color",
    "temperature_color",
    "humidity_color",
    "battery_color",
    "color_correction",
    "color_tint",
]
_REQUIRED_COLORS = [
    "text_color",
    "calendar_header_color",
    "calendar_text_color",
    "calendar_body_color",
]
_BOOLS = [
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
]
_INTS = [
    "brightness",
    "saturation",
    "time_mode",
    "volume",
    "radio_volume",
    "app_volume",
    "alert_volume",
]
_DURATIONS = ["app_duration_ms", "transition_duration_ms"]
_WORDS: dict[str, Any] = {
    "transition_direction": TransitionDirection,
    "time_separator_mode": TimeSeparatorMode,
    "date_order": DateOrder,
    "date_separator": DateSeparator,
    "date_year_mode": DateYearMode,
    "clock_face": ClockFace,
    "music_source": MusicSource,
}
_WORD_CHOICES = [
    (field, word) for field, alias in _WORDS.items() for word in get_args(alias)
]
_BAR_COLORS = [
    "active_color",
    "inactive_color",
    "weekend_active_color",
    "weekend_inactive_color",
]
_DAYS = [
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
]
# One valid value for each field, to build an update that sets all of them.
_VALUES: dict[str, Any] = {
    **dict.fromkeys(_BOOLS, True),
    **dict.fromkeys(_INTS, 5),
    **dict.fromkeys(_DURATIONS, 100),
    **dict.fromkeys(_NULLABLE_COLORS + _REQUIRED_COLORS, "#102030"),
    **{field: get_args(alias)[0] for field, alias in _WORDS.items()},
    "gamma": 2.5,
    "transition_effect": "Fade",
    "scroll": "loop",
    "weekday_bar": WeekdayBarUpdate(show=False),
    "date_weekday_bar": WeekdayBarUpdate(show=True),
}


def _update(**values: Any) -> SettingsUpdate:
    return SettingsUpdate(**values)


def _bar(**values: Any) -> WeekdayBarUpdate:
    return WeekdayBarUpdate(**values)


def _set(model: RequestModel, field: str, value: object) -> None:
    setattr(model, field, value)


@pytest.mark.parametrize(
    "name",
    [
        "SettingsUpdate",
        "WeekdayBarUpdate",
        "TransitionDirection",
        "TimeSeparatorMode",
        "DateOrder",
        "DateSeparator",
        "DateYearMode",
        "ClockFace",
        "MusicSource",
        "WeekendDay",
    ],
)
def test_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__
    assert hasattr(awtrixng, name)


def test_words_of_the_aliases() -> None:
    assert get_args(TransitionDirection) == ("normal", "reverse")
    assert get_args(TimeSeparatorMode) == ("steady", "blink", "pulse")
    assert get_args(DateOrder) == ("dayMonthYear", "monthDayYear", "yearMonthDay")
    assert get_args(DateSeparator) == ("dot", "slash", "dash")
    assert get_args(DateYearMode) == ("none", "twoDigit", "fourDigit")
    assert get_args(ClockFace) == ("sheet", "ring", "flap", "month", "big")
    assert get_args(MusicSource) == ("auto", "playback", "microphone")
    assert get_args(WeekendDay) == tuple(_DAYS)


def test_fields_of_the_update_are_those_of_the_settings() -> None:
    update_fields = SettingsUpdate.model_fields
    settings_fields = Settings.model_fields

    assert list(update_fields) == list(settings_fields)
    assert len(update_fields) == 46
    for name, field in update_fields.items():
        assert field.validation_alias == settings_fields[name].validation_alias
        assert field.serialization_alias == settings_fields[name].serialization_alias


def test_fields_of_the_bar_are_those_of_the_settings_bar() -> None:
    assert list(WeekdayBarUpdate.model_fields) == list(WeekdayBar.model_fields)


def test_wire_names_of_the_update() -> None:
    values: dict[str, Any] = dict.fromkeys(_SETTINGS_NAMES, 1)
    update = SettingsUpdate.model_construct(**values)
    dumped = update.model_dump(by_alias=True, exclude_unset=True, warnings=False)

    assert list(dumped) == list(_SETTINGS_NAMES.values())
    assert len(dumped) == 46


def test_wire_names_of_the_bar() -> None:
    values: dict[str, Any] = dict.fromkeys(_BAR_NAMES, 1)
    bar = WeekdayBarUpdate.model_construct(**values)
    dumped = bar.model_dump(by_alias=True, exclude_unset=True, warnings=False)

    assert list(dumped) == list(_BAR_NAMES.values())


def test_the_update_sets_every_field_in_the_order_of_the_settings() -> None:
    assert set(_VALUES) == set(_SETTINGS_NAMES)

    update = SettingsUpdate(**_VALUES)

    assert list(_wire_dump(update)) == list(_SETTINGS_NAMES.values())


def test_the_wire_order_has_the_weekday_bar_before_the_date_bar() -> None:
    update = _update(date_weekday_bar=_bar(show=True), weekday_bar=_bar(show=False))

    assert list(_wire_dump(update).items()) == [
        ("weekdayBar", {"show": False}),
        ("dateWeekdayBar", {"show": True}),
    ]


def test_time24h_is_the_wire_name_of_time_24h() -> None:
    assert _wire_dump(_update(time_24h=False)) == {"time24h": False}
    assert _wire_dump(SettingsUpdate.model_validate({"time24h": True})) == {
        "time24h": True
    }


def test_a_field_that_is_not_set_is_not_sent() -> None:
    assert _wire_dump(SettingsUpdate()) == {}
    assert _wire_dump(_update(brightness=5)) == {"brightness": 5}
    assert _wire_dump(_bar(show=True)) == {"show": True}
    assert _wire_dump(_bar()) == {}


def test_a_field_that_is_set_to_its_default_is_sent() -> None:
    assert _wire_dump(_update(uppercase=False, brightness=0)) == {
        "uppercase": False,
        "brightness": 0,
    }


@pytest.mark.parametrize("field", _NULLABLE_COLORS)
def test_a_nullable_color_is_sent_as_null(field: str) -> None:
    update = _update(**{field: None})

    assert _wire_dump(update) == {_SETTINGS_NAMES[field]: None}
    assert field in update.model_fields_set


@pytest.mark.parametrize("field", _NULLABLE_COLORS)
def test_a_nullable_color_can_be_assigned_none(field: str) -> None:
    update = _update(**{field: "#FFFFFF"})
    _set(update, field, None)

    assert _wire_dump(update) == {_SETTINGS_NAMES[field]: None}


@pytest.mark.parametrize(
    "field",
    [name for name in _SETTINGS_NAMES if name not in _NULLABLE_COLORS],
)
def test_no_other_field_takes_none(field: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _update(**{field: None})
    update = SettingsUpdate()
    with pytest.raises(ValidationError, match="None is not allowed"):
        _set(update, field, None)
    assert field not in update.model_fields_set


@pytest.mark.parametrize("field", _BAR_NAMES)
def test_no_member_of_the_bar_takes_none(field: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _bar(**{field: None})
    bar = WeekdayBarUpdate()
    with pytest.raises(ValidationError, match="None is not allowed"):
        _set(bar, field, None)


@pytest.mark.parametrize("field", _BOOLS)
@pytest.mark.parametrize("value", [0, 1, "true", "yes", 1.0, [], {}])
def test_a_switch_takes_only_a_bool(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _update(**{field: value})


@pytest.mark.parametrize("field", _BOOLS)
def test_a_switch_is_sent_as_a_bool(field: str) -> None:
    assert _wire_dump(_update(**{field: True})) == {_SETTINGS_NAMES[field]: True}
    assert _wire_dump(_update(**{field: False})) == {_SETTINGS_NAMES[field]: False}


@pytest.mark.parametrize("field", _INTS)
@pytest.mark.parametrize("value", [True, False, 1.0, 5.5, "5", b"5"])
def test_a_number_takes_only_an_int(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _update(**{field: value})


@pytest.mark.parametrize("field", _INTS)
@pytest.mark.parametrize("value", [-1, 0, 255, 256, 101, 2**40])
def test_the_ranges_of_the_clock_are_not_checked(field: str, value: int) -> None:
    assert _wire_dump(_update(**{field: value})) == {_SETTINGS_NAMES[field]: value}


@pytest.mark.parametrize("value", [1, 2, 2.5, 1.899999976, 1e-45, 1e-10, 0, -1])
def test_gamma_takes_an_int_or_a_float(value: float) -> None:
    assert _wire_dump(_update(gamma=value)) == {"gamma": value}


@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), -float("inf"), True, False, "2"]
)
def test_gamma_refuses_what_is_not_a_finite_number(value: object) -> None:
    with pytest.raises(ValidationError):
        _update(gamma=value)


# The numbers around the largest 32-bit float, as awtrix-linux kept them: each
# of these was read back as the largest 32-bit float or a close one.
@pytest.mark.parametrize(
    "value",
    [3.4e38, 3.4028234663852886e38, 3.4028235e38, 3.40282356e38],
)
def test_gamma_takes_what_awtrix_linux_kept(value: float) -> None:
    assert _wire_dump(_update(gamma=value)) == {"gamma": value}


# Each of these was read back as null on awtrix-linux. The two integers are
# beyond any float and are refused with the same message.
@pytest.mark.parametrize(
    "value",
    [
        3.4028235677973366e38,
        3.40282357e38,
        3.4028236e38,
        3.5e38,
        1e39,
        1e300,
        10**40,
        2**200,
        10**400,
    ],
)
def test_gamma_refuses_what_awtrix_linux_read_back_as_null(value: float) -> None:
    with pytest.raises(ValidationError, match="a gamma must be below"):
        _update(gamma=value)


@pytest.mark.parametrize("field", _DURATIONS)
def test_a_duration_takes_milliseconds_or_a_timedelta(field: str) -> None:
    name = _SETTINGS_NAMES[field]

    assert _wire_dump(_update(**{field: 1500})) == {name: 1500}
    assert _wire_dump(_update(**{field: timedelta(seconds=1.5)})) == {name: 1500}
    assert _wire_dump(_update(**{field: 0})) == {name: 0}


@pytest.mark.parametrize("field", _DURATIONS)
@pytest.mark.parametrize(
    "value", [True, 1.5, "5", timedelta(microseconds=500), timedelta(seconds=0.0005)]
)
def test_a_duration_of_the_wrong_kind_is_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _update(**{field: value})


@pytest.mark.parametrize("field", _DURATIONS)
def test_a_negative_duration_is_sent_for_the_clock_to_refuse(field: str) -> None:
    assert _wire_dump(_update(**{field: -1})) == {_SETTINGS_NAMES[field]: -1}


def test_the_app_duration_takes_up_to_the_largest_int64() -> None:
    assert _wire_dump(_update(app_duration_ms=2**63 - 1)) == {
        "appDurationMs": 2**63 - 1
    }
    for value in (2**63, 2**64, 10**30):
        with pytest.raises(ValidationError):
            _update(app_duration_ms=value)


def test_the_transition_duration_has_no_upper_limit_here() -> None:
    assert _wire_dump(_update(transition_duration_ms=2**31)) == {
        "transitionDurationMs": 2**31
    }


@pytest.mark.parametrize("value", [-1, 0, 16777215, 16777216, "#fff", "FF0000"])
@pytest.mark.parametrize("field", _NULLABLE_COLORS + _REQUIRED_COLORS)
def test_the_color_forms_are_accepted_or_refused_as_everywhere(
    field: str, value: int | str
) -> None:
    valid = isinstance(value, str) or 0 <= value <= 0xFFFFFF
    if valid:
        assert _SETTINGS_NAMES[field] in _wire_dump(_update(**{field: value}))
    else:
        with pytest.raises(ValidationError):
            _update(**{field: value})


@pytest.mark.parametrize("field", _NULLABLE_COLORS + _REQUIRED_COLORS)
def test_every_color_form_is_sent_as_the_clock_reads_it(field: str) -> None:
    name = _SETTINGS_NAMES[field]

    assert _wire_dump(_update(**{field: Color(255, 0, 0)})) == {name: "#FF0000"}
    assert _wire_dump(_update(**{field: "#0f0"})) == {name: "#00FF00"}
    assert _wire_dump(_update(**{field: 255})) == {name: "#0000FF"}
    assert _wire_dump(_update(**{field: (1, 2, 3)})) == {name: "#010203"}
    assert _wire_dump(_update(**{field: Hsv(0, 100, 100)})) == {
        name: ["HSV", 0, 100, 100]
    }
    assert _wire_dump(_update(**{field: ["HSV", 10, 20, 30]})) == {
        name: ["HSV", 10, 20, 30]
    }


@pytest.mark.parametrize("field", _NULLABLE_COLORS + _REQUIRED_COLORS)
@pytest.mark.parametrize(
    "value", ["palette", "green", "#GGGGGG", "", 1.5, True, {"h": 0}, [1, 2]]
)
def test_a_value_that_is_no_color_is_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _update(**{field: value})


@pytest.mark.parametrize("field", _BAR_COLORS)
def test_the_colors_of_the_bar(field: str) -> None:
    name = _BAR_NAMES[field]

    assert _wire_dump(_bar(**{field: "#f00"})) == {name: "#FF0000"}
    assert _wire_dump(_bar(**{field: Hsv(1, 2, 3)})) == {name: ["HSV", 1, 2, 3]}
    for value in ("palette", "red", 1.5, 16777216):
        with pytest.raises(ValidationError):
            _bar(**{field: value})


@pytest.mark.parametrize(("field", "word"), _WORD_CHOICES)
def test_every_word_is_sent_unchanged(field: str, word: str) -> None:
    assert _wire_dump(_update(**{field: word})) == {_SETTINGS_NAMES[field]: word}


@pytest.mark.parametrize(("field", "word"), _WORD_CHOICES)
def test_every_word_can_be_assigned(field: str, word: str) -> None:
    update = SettingsUpdate()
    _set(update, field, word)

    assert _wire_dump(update) == {_SETTINGS_NAMES[field]: word}


@pytest.mark.parametrize(("field", "word"), _WORD_CHOICES)
def test_a_word_in_another_case_is_refused(field: str, word: str) -> None:
    for other in (word.upper(), word.capitalize(), word + " ", " " + word):
        if other != word:
            with pytest.raises(ValidationError):
                _update(**{field: other})


@pytest.mark.parametrize("field", _WORDS)
@pytest.mark.parametrize("value", ["", "bogus", "palette", 1, True, b"normal", []])
def test_other_words_are_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _update(**{field: value})


def test_the_transition_effect_is_any_text() -> None:
    assert _wire_dump(_update(transition_effect="Rain")) == {"transitionEffect": "Rain"}
    assert _wire_dump(_update(transition_effect="nope")) == {"transitionEffect": "nope"}
    for value in (1, True, b"Rain", ["Rain"]):
        with pytest.raises(ValidationError):
            _update(transition_effect=value)


@pytest.mark.parametrize("day", _DAYS)
def test_every_weekend_day_is_sent(day: str) -> None:
    assert _wire_dump(_bar(weekend_days=[day])) == {"weekendDays": [day]}


def test_weekend_days_take_a_list_or_a_tuple_in_any_order() -> None:
    assert _wire_dump(_bar(weekend_days=["friday", "monday"])) == {
        "weekendDays": ["friday", "monday"]
    }
    assert _wire_dump(_bar(weekend_days=("sunday", "sunday"))) == {
        "weekendDays": ["sunday", "sunday"]
    }
    assert _wire_dump(_bar(weekend_days=[])) == {"weekendDays": []}
    assert _wire_dump(_bar(weekend_days=())) == {"weekendDays": []}


@pytest.mark.parametrize(
    "value",
    [
        "sunday",
        ["Sunday"],
        ["SUNDAY"],
        ["mon"],
        [""],
        [" monday"],
        ["monday", "nope"],
        [1],
        [None],
        {"sunday"},
        {"sunday": 1},
        b"sunday",
        True,
    ],
)
def test_other_weekend_days_are_refused(value: object) -> None:
    with pytest.raises(ValidationError):
        _bar(weekend_days=value)


@pytest.mark.parametrize("value", [0, 1, "true", 1.0, []])
@pytest.mark.parametrize("field", ["show", "start_on_monday"])
def test_a_switch_of_the_bar_takes_only_a_bool(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _bar(**{field: value})


@pytest.mark.parametrize("field", ["show", "start_on_monday"])
def test_a_switch_of_the_bar_is_sent(field: str) -> None:
    assert _wire_dump(_bar(**{field: False})) == {_BAR_NAMES[field]: False}


def test_the_bar_is_sent_in_the_order_of_its_members() -> None:
    bar = _bar(
        weekend_inactive_color="#444444",
        weekend_active_color="#333333",
        inactive_color="#222222",
        active_color="#111111",
        weekend_days=["monday"],
        start_on_monday=False,
        show=True,
    )

    assert list(_wire_dump(bar)) == list(_BAR_NAMES.values())


def test_scroll_takes_a_word_or_a_scroll() -> None:
    assert _wire_dump(_update(scroll="bounce")) == {"scroll": "bounce"}
    assert _wire_dump(_update(scroll=Scroll(mode="loop", speed=50))) == {
        "scroll": {"mode": "loop", "speed": 50}
    }


@pytest.mark.parametrize("value", ["", "LOOP", "Loop", "nope", 1, True, []])
def test_scroll_refuses_other_values(value: object) -> None:
    with pytest.raises(ValidationError):
        _update(scroll=value)


@pytest.mark.parametrize("value", ["x", 1, [], True, WeekdayBar(show=True)])
def test_a_nested_object_takes_only_its_own_model(value: object) -> None:
    with pytest.raises(ValidationError):
        _update(weekday_bar=value)
    with pytest.raises(ValidationError):
        _update(date_weekday_bar=value)


def test_a_nested_object_given_as_a_dict_is_validated() -> None:
    update = _update(weekday_bar={"startOnMonday": True}, scroll={"mode": "loop"})

    assert _wire_dump(update) == {
        "scroll": {"mode": "loop"},
        "weekdayBar": {"startOnMonday": True},
    }
    with pytest.raises(ValidationError):
        _update(weekday_bar={"show": "yes"})
    with pytest.raises(ValidationError):
        _update(scroll={"mode": "Loop"})
    with pytest.raises(ValidationError):
        _update(date_weekday_bar={"surprise": True})


def test_a_nested_model_with_nothing_set_is_still_a_value() -> None:
    update = _update(scroll=Scroll(), weekday_bar=_bar())

    assert _wire_dump(update) == {"scroll": {}, "weekdayBar": {}}


def test_an_unknown_field_is_refused_and_named() -> None:
    with pytest.raises(ValidationError, match="surprise"):
        _update(surprise=1)
    with pytest.raises(ValidationError, match="surprise"):
        _bar(surprise=1)
    with pytest.raises(ValidationError, match="surprise"):
        SettingsUpdate.model_validate({"surprise": 1})


def test_time_24h_is_taken_by_its_name_and_by_its_wire_name() -> None:
    assert _wire_dump(_update(time_24h=True)) == {"time24h": True}
    assert _wire_dump(SettingsUpdate.model_validate({"time_24h": True})) == {
        "time24h": True
    }


def test_the_other_wire_names_are_taken_when_validating() -> None:
    update = SettingsUpdate.model_validate(
        {"appDurationMs": 5, "weekdayBar": {"startOnMonday": False}}
    )

    assert _wire_dump(update) == {
        "appDurationMs": 5,
        "weekdayBar": {"startOnMonday": False},
    }


def test_an_assignment_is_validated() -> None:
    update = _update(brightness=5)

    with pytest.raises(ValidationError):
        _set(update, "brightness", "5")
    with pytest.raises(ValidationError):
        _set(update, "transition_direction", "Normal")
    with pytest.raises(ValidationError):
        _set(update, "weekday_bar", 5)

    assert _wire_dump(update) == {"brightness": 5}


def test_an_assignment_sets_the_field() -> None:
    update = SettingsUpdate()
    update.brightness = 9
    update.weekday_bar = _bar(show=True)

    assert _wire_dump(update) == {"brightness": 9, "weekdayBar": {"show": True}}


def test_a_copy_validates_its_changes() -> None:
    update = _update(brightness=5)

    assert _wire_dump(update.model_copy(update={"volume": 7})) == {
        "brightness": 5,
        "volume": 7,
    }
    with pytest.raises(ValidationError):
        update.model_copy(update={"volume": "7"})
    with pytest.raises(ValidationError):
        update.model_copy(update={"date_order": "DayMonthYear"})
    with pytest.raises(ValidationError):
        update.model_copy(update={"gamma": None})


def test_a_copy_can_set_a_nullable_color_to_none() -> None:
    copied = _update(brightness=5).model_copy(update={"time_color": None})

    assert _wire_dump(copied) == {"brightness": 5, "timeColor": None}


def test_a_change_in_place_of_the_weekend_days_is_checked_when_sending() -> None:
    bar = _bar(weekend_days=["sunday"])
    assert bar.weekend_days is not None
    bar.weekend_days.append("Monday")  # type: ignore[attr-defined]
    update = _update(weekday_bar=bar)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(update)
    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(bar)


def test_a_change_in_place_that_is_valid_is_sent() -> None:
    bar = _bar(weekend_days=["sunday"])
    assert bar.weekend_days is not None
    bar.weekend_days.append("monday")  # type: ignore[attr-defined]

    assert _wire_dump(_update(weekday_bar=bar)) == {
        "weekdayBar": {"weekendDays": ["sunday", "monday"]}
    }


def test_a_nested_model_that_was_changed_in_place_is_checked() -> None:
    bar = _bar(show=True)
    update = _update(weekday_bar=bar)
    bar.__dict__["show"] = "yes"

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(update)


def test_the_dumps() -> None:
    update = _update(
        time_24h=True,
        app_duration_ms=timedelta(seconds=2),
        weekday_bar=_bar(start_on_monday=True),
        text_color=Color(1, 2, 3),
    )

    assert update.model_dump(by_alias=True, exclude_unset=True, mode="json") == {
        "textColor": "#010203",
        "appDurationMs": 2000,
        "time24h": True,
        "weekdayBar": {"startOnMonday": True},
    }
    assert json.loads(
        update.model_dump_json(by_alias=True, exclude_unset=True)
    ) == _wire_dump(update)
    assert _wire_dump(SettingsUpdate.model_validate(_wire_dump(update))) == (
        _wire_dump(update)
    )


def test_the_nullable_colors_are_exactly_these_seven() -> None:
    nullable = {
        name
        for name, field in SettingsUpdate.model_fields.items()
        if any(type(item).__name__ == "_NullableMarker" for item in field.metadata)
    }

    assert nullable == set(_NULLABLE_COLORS)
    assert len(nullable) == 7


def test_the_groups_of_fields_cover_the_update() -> None:
    covered = (
        set(_NULLABLE_COLORS)
        | set(_REQUIRED_COLORS)
        | set(_BOOLS)
        | set(_INTS)
        | set(_DURATIONS)
        | set(_WORDS)
        | {"gamma", "transition_effect", "scroll", "weekday_bar", "date_weekday_bar"}
    )

    assert covered == set(SettingsUpdate.model_fields)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("text_color", "hunter2-not-a-color"),
        ("transition_effect", 12345),
        ("brightness", "secret-value-1"),
        ("scroll", "secret-word-2"),
        ("date_order", "secret-word-3"),
        ("gamma", "secret-gamma-4"),
        ("app_duration_ms", "secret-time-5"),
    ],
)
def test_errors_do_not_show_the_value(field: str, value: object) -> None:
    with pytest.raises(ValidationError) as error:
        _update(**{field: value})

    assert str(value) not in str(error.value)


def test_errors_of_the_bar_do_not_show_the_value() -> None:
    with pytest.raises(ValidationError) as error:
        _bar(weekend_days=["secret-day-6"])

    assert "secret-day-6" not in str(error.value)
