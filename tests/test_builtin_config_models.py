"""Tests for the models of the settings of the built-in apps."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import (
    BuiltinAppConfig,
    BuiltinAppField,
    Color,
    ConfigWriteResult,
    ResponseModel,
    ScriptError,
    ScriptErrorInfo,
)
from tests.answers import DATE_CONFIG, NO_SETTINGS_CONFIG, TIME_CONFIG
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    BuiltinAppField: {
        "key": "key",
        "type": "type",
        "group": "group",
        "path": "path",
        "nullable": "nullable",
        "options": "options",
        "default": "default",
        "value": "value",
    },
    BuiltinAppConfig: {"name": "name", "fields": "fields", "warnings": "warnings"},
    ConfigWriteResult: {"ok": "ok", "name": "name", "error": "error"},
}
_ANSWERS = [TIME_CONFIG, DATE_CONFIG, NO_SETTINGS_CONFIG]


def _parse(answer: dict[str, Any]) -> BuiltinAppConfig:
    return BuiltinAppConfig.model_validate_json(json.dumps(answer))


def _field(type_: str, value: Any, default: Any = None) -> BuiltinAppField:
    return BuiltinAppField.model_validate(
        {"key": "k", "type": type_, "path": ["k"], "default": default, "value": value}
    )


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", _ANSWERS, ids=["time", "date", "no-settings"])
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", _ANSWERS, ids=["time", "date", "no-settings"])
def test_an_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_the_time_answer_has_its_settings() -> None:
    config = _parse(TIME_CONFIG)

    assert config.name == "Time"
    assert config.warnings == []
    assert [field.key for field in config.fields][:3] == [
        "timeMode",
        "time24h",
        "timeLeadingZero",
    ]
    assert config.field("weekdayBar.show").path == ["weekdayBar", "show"]
    assert config.field("timeMode").options == [0, 1, 2, 3, 4, 5, 6]
    assert config.field("timeColor").nullable is True
    assert config.field("time24h").nullable is None
    assert config.field("time24h").options is None
    assert config.field("time24h").group == "time"


def test_the_date_answer_has_its_settings() -> None:
    config = _parse(DATE_CONFIG)

    assert config.name == "Date"
    assert config.field("dateOrder").options == [
        "dayMonthYear",
        "monthDayYear",
        "yearMonthDay",
    ]
    assert config.field("dateColor").nullable is True


def test_an_app_without_settings_has_no_fields() -> None:
    config = _parse(NO_SETTINGS_CONFIG)

    assert config.fields == []
    assert config.warnings == []


def test_fields_and_warnings_default_to_empty_lists() -> None:
    config = BuiltinAppConfig.model_validate({"name": "Status"})

    assert config.fields == []
    assert config.warnings == []
    assert config.fields is not BuiltinAppConfig.model_validate({"name": "x"}).fields


def test_unknown_keys_are_kept() -> None:
    answer = {**TIME_CONFIG, "profile": "x"}
    answer["fields"] = [{**TIME_CONFIG["fields"][0], "unit": "h"}]

    config = _parse(answer)

    assert config.model_extra == {"profile": "x"}
    assert config.fields[0].model_extra == {"unit": "h"}
    assert unknown_fields(config) == ["profile", "unit"]


def test_json_types_stay() -> None:
    config = _parse(TIME_CONFIG)

    assert config.field("time24h").value is True
    assert config.field("timeMode").value == 1
    assert type(config.field("timeMode").value) is int
    assert config.field("timeSeparatorMode").value == "pulse"
    assert config.field("timeColor").value is None
    assert config.field("calendarHeaderColor").value == 16711680
    assert type(config.field("calendarHeaderColor").value) is int
    assert config.field("weekdayBar.weekendDays").value == ["sunday", "saturday"]


def test_a_string_that_looks_like_a_number_stays_a_string() -> None:
    field = _field("select", "1")

    assert field.value == "1"
    assert type(field.value) is str


def test_a_bool_and_a_number_stay_apart() -> None:
    assert _field("select", 1).value is not True
    assert type(_field("bool", True).value) is bool


def test_a_missing_field_is_an_error() -> None:
    answer = {"key": "k", "type": "bool", "path": ["k"], "default": True}

    with pytest.raises(ValueError, match="value"):
        BuiltinAppField.model_validate(answer)


def test_field_finds_a_setting_by_its_key() -> None:
    config = _parse(TIME_CONFIG)

    assert config.field("timeColor") is config.fields[6]


@pytest.mark.parametrize("key", ["", "nope", "weekdayBar", "TIME24H"])
def test_field_raises_key_error_for_an_unknown_key(key: str) -> None:
    with pytest.raises(KeyError):
        _parse(TIME_CONFIG).field(key)


def test_field_raises_key_error_without_settings() -> None:
    with pytest.raises(KeyError):
        _parse(NO_SETTINGS_CONFIG).field("time24h")


def test_value_as_color_reads_a_number() -> None:
    config = _parse(TIME_CONFIG)

    assert config.field("calendarHeaderColor").value_as_color() == Color(255, 0, 0)
    assert config.field("weekdayBar.inactiveColor").value_as_color() == Color(
        0x66, 0x66, 0x66
    )


def test_default_as_color_reads_the_factory_value() -> None:
    field = _field("color", 0x112233, 0x445566)

    assert field.default_as_color() == Color.from_int(0x445566)
    assert field.value_as_color() == Color.from_int(0x112233)


def test_a_null_color_is_none() -> None:
    field = _parse(TIME_CONFIG).field("timeColor")

    assert field.value_as_color() is None
    assert field.default_as_color() is None


@pytest.mark.parametrize("number", [0, 16777215])
def test_the_ends_of_the_range_are_colors(number: int) -> None:
    assert _field("color", number).value_as_color() == Color.from_int(number)


@pytest.mark.parametrize("number", [-1, 16777216, 2**31, 2**32 + 5])
def test_a_number_outside_the_range_is_refused(number: int) -> None:
    with pytest.raises(ValueError, match="out of range") as raised:
        _field("color", number).value_as_color()

    assert str(number) not in str(raised.value)


@pytest.mark.parametrize("value", [True, False, 1.5, "#FF0000", [1, 2, 3], {}])
def test_a_value_that_is_not_a_number_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match="does not hold a color number"):
        _field("color", value).value_as_color()


@pytest.mark.parametrize("type_", ["bool", "select", "days", "other"])
def test_a_setting_that_is_not_a_color_is_refused(type_: str) -> None:
    field = _field(type_, 0, 0)

    with pytest.raises(ValueError, match="is not a color"):
        field.value_as_color()
    with pytest.raises(ValueError, match="is not a color"):
        field.default_as_color()


def test_the_default_is_checked_by_default_as_color() -> None:
    field = _field("color", 1, 16777216)

    assert field.value_as_color() == Color.from_int(1)
    with pytest.raises(ValueError, match="out of range"):
        field.default_as_color()


def test_a_write_result_without_error() -> None:
    result = ConfigWriteResult.model_validate_json(
        '{"ok":true,"name":"Time","error":null}'
    )

    assert result.ok is True
    assert result.name == "Time"
    assert result.error is None
    result.raise_for_error()


def test_a_missing_error_is_none() -> None:
    result = ConfigWriteResult.model_validate({"ok": True, "name": "Time"})

    assert result.error is None
    result.raise_for_error()


def test_a_write_result_keeps_unknown_keys() -> None:
    result = ConfigWriteResult.model_validate({"ok": True, "name": "T", "more": 1})

    assert result.model_extra == {"more": 1}


def test_the_error_of_a_script_is_parsed() -> None:
    result = ConfigWriteResult.model_validate(
        {
            "ok": False,
            "name": "clock",
            "error": {"message": "nil value", "line": 7, "hook": "draw"},
        }
    )

    assert result.error == ScriptErrorInfo(message="nil value", line=7, hook="draw")


def test_raise_for_error_raises_script_error() -> None:
    result = ConfigWriteResult.model_validate(
        {
            "ok": True,
            "name": "clock",
            "error": {"message": "nil value", "line": 7, "hook": "draw"},
        }
    )

    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()

    assert (raised.value.message, raised.value.line, raised.value.hook) == (
        "nil value",
        7,
        "draw",
    )


def test_raise_for_error_keeps_a_missing_line_and_hook() -> None:
    result = ConfigWriteResult.model_validate(
        {"ok": True, "name": "clock", "error": {"message": "broken"}}
    )

    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()

    assert (raised.value.line, raised.value.hook) == (None, None)


def test_raise_for_error_does_not_look_at_ok() -> None:
    failed = ConfigWriteResult.model_validate({"ok": False, "name": "T"})

    failed.raise_for_error()
