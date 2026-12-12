"""Tests for the models of the settings that a script offers."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import Color, ResponseModel, ScriptConfig, ScriptConfigField
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    ScriptConfigField: {
        "key": "key",
        "type": "type",
        "label": "label",
        "help": "help",
        "unit": "unit",
        "group": "group",
        "hint": "hint",
        "min": "min",
        "max": "max",
        "step": "step",
        "maxlen": "maxlen",
        "options": "options",
        "default": "default",
        "value": "value",
    },
    ScriptConfig: {"name": "name", "fields": "fields", "warnings": "warnings"},
}

# A script with one setting of each type, as awtrix-linux listed it.
_SIX_TYPES: dict[str, Any] = {
    "name": "weather",
    "fields": [
        {
            "key": "who",
            "type": "text",
            "label": "Your name",
            "help": "the name",
            "group": "Names",
            "hint": "Anna",
            "maxlen": 8,
            "default": "World",
            "value": "World",
        },
        {
            "key": "on",
            "type": "bool",
            "label": "Switch",
            "default": True,
            "value": True,
        },
        {
            "key": "every",
            "type": "number",
            "label": "Refresh",
            "unit": "min",
            "min": 1,
            "max": 60,
            "step": 5,
            "default": 15,
            "value": 15,
        },
        {
            "key": "mode",
            "type": "select",
            "label": "Show",
            "options": ["now", "today", "week"],
            "default": "now",
            "value": "now",
        },
        {
            "key": "bright",
            "type": "slider",
            "label": "Brightness",
            "unit": "%",
            "min": 0,
            "max": 100,
            "default": 80,
            "value": 80,
        },
        {
            "key": "tint",
            "type": "color",
            "label": "Color",
            "default": 16746496,
            "value": 65280,
        },
    ],
    "warnings": [],
}
# A script without a line of settings, and one whose lines were read in part.
_NO_SETTINGS: dict[str, Any] = {"name": "plain", "fields": [], "warnings": []}
_WITH_WARNINGS: dict[str, Any] = {
    "name": "odd",
    "fields": [
        {"key": "ok", "type": "text", "label": "Fine", "default": "x", "value": "x"}
    ],
    "warnings": [
        "line 2: bad: unknown type ''",
        "line 3: '1bad' is not a usable key",
        "line 5: sel: select needs options",
    ],
}
_ANSWERS = [_SIX_TYPES, _NO_SETTINGS, _WITH_WARNINGS]
_IDS = ["six-types", "no-settings", "warnings"]


def _parse(answer: dict[str, Any]) -> ScriptConfig:
    return ScriptConfig.model_validate_json(json.dumps(answer))


def _field(type_: str, value: Any, default: Any = None) -> ScriptConfigField:
    return ScriptConfigField.model_validate(
        {"key": "k", "type": type_, "label": "K", "default": default, "value": value}
    )


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
def test_an_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_all_six_types_are_read() -> None:
    config = _parse(_SIX_TYPES)

    assert config.name == "weather"
    assert [field.type for field in config.fields] == [
        "text",
        "bool",
        "number",
        "select",
        "slider",
        "color",
    ]
    assert config.field("who").maxlen == 8
    assert config.field("who").hint == "Anna"
    assert config.field("who").group == "Names"
    assert config.field("every").unit == "min"
    assert (config.field("every").min, config.field("every").max) == (1, 60)
    assert config.field("every").step == 5
    assert config.field("mode").options == ["now", "today", "week"]
    assert config.field("tint").value == 65280
    assert config.field("tint").default == 16746496


def test_a_missing_optional_key_differs_from_a_null() -> None:
    field = ScriptConfigField.model_validate(
        {
            "key": "k",
            "type": "text",
            "label": "K",
            "hint": None,
            "default": "",
            "value": "",
        }
    )

    assert field.help is None
    assert "help" not in field.model_fields_set
    assert field.hint is None
    assert "hint" in field.model_fields_set


def test_a_script_without_settings_has_no_fields() -> None:
    config = _parse(_NO_SETTINGS)

    assert config.fields == []
    assert config.warnings == []
    with pytest.raises(KeyError):
        config.field("who")


def test_fields_and_warnings_default_to_empty_lists() -> None:
    config = ScriptConfig.model_validate({"name": "plain"})

    assert config.fields == []
    assert config.warnings == []
    assert config.fields is not ScriptConfig.model_validate({"name": "x"}).fields


def test_warnings_are_kept_as_text() -> None:
    assert _parse(_WITH_WARNINGS).warnings == [
        "line 2: bad: unknown type ''",
        "line 3: '1bad' is not a usable key",
        "line 5: sel: select needs options",
    ]


def test_a_type_and_a_key_that_are_not_known_are_kept() -> None:
    answer = {
        "name": "x",
        "profile": 1,
        "fields": [
            {
                "key": "k",
                "type": "gizmo",
                "label": "K",
                "extra": [1],
                "default": 3,
                "value": 3,
            }
        ],
    }

    config = _parse(answer)

    assert config.fields[0].type == "gizmo"
    assert config.model_extra == {"profile": 1}
    assert config.fields[0].model_extra == {"extra": [1]}
    assert unknown_fields(config) == ["profile", "extra"]


@pytest.mark.parametrize("value", [None, True, "", 0, 1.5, ["a"], {"a": 1}])
def test_a_default_and_a_value_may_be_any_json(value: Any) -> None:
    field = _field("text", value, value)

    assert field.value == value
    assert field.default == value


def test_json_types_stay() -> None:
    config = _parse(_SIX_TYPES)

    assert config.field("on").value is True
    assert type(config.field("every").value) is int
    assert type(config.field("who").value) is str
    assert type(config.field("tint").value) is int


def test_a_number_that_came_back_as_a_float_stays_a_float() -> None:
    field = ScriptConfigField.model_validate_json(
        '{"key":"n","type":"number","label":"N","default":0,"value":2147483647.0}'
    )

    assert type(field.value) is float
    assert type(field.default) is int


def test_limits_keep_their_numbers() -> None:
    field = ScriptConfigField.model_validate_json(
        '{"key":"n","type":"number","label":"N","min":0.5,"max":60,"step":2.5,'
        '"default":1,"value":1}'
    )

    assert (type(field.min), type(field.max), type(field.step)) == (float, int, float)


def test_a_missing_required_key_is_an_error() -> None:
    with pytest.raises(ValueError, match="label"):
        ScriptConfigField.model_validate(
            {"key": "k", "type": "bool", "default": True, "value": True}
        )
    with pytest.raises(ValueError, match="value"):
        ScriptConfigField.model_validate(
            {"key": "k", "type": "bool", "label": "K", "default": True}
        )


@pytest.mark.parametrize("key", ["", "nope", "WHO", "who "])
def test_field_raises_key_error_for_an_unknown_key(key: str) -> None:
    with pytest.raises(KeyError):
        _parse(_SIX_TYPES).field(key)


def test_field_finds_a_setting_by_its_key() -> None:
    config = _parse(_SIX_TYPES)

    assert config.field("every") is config.fields[2]


def test_value_as_color_reads_a_number() -> None:
    config = _parse(_SIX_TYPES)

    assert config.field("tint").value_as_color() == Color(0, 255, 0)
    assert config.field("tint").default_as_color() == Color.from_int(16746496)


@pytest.mark.parametrize("number", [0, 16777215])
def test_the_ends_of_the_range_are_colors(number: int) -> None:
    assert _field("color", number).value_as_color() == Color.from_int(number)


@pytest.mark.parametrize("number", [-1, 16777216, 2**31, 2**32 + 5])
def test_a_number_outside_the_range_is_refused(number: int) -> None:
    with pytest.raises(ValueError, match="out of range") as raised:
        _field("color", number).value_as_color()

    assert str(number) not in str(raised.value)


@pytest.mark.parametrize("value", [None, True, False, 1.5, "#FF0000", [1, 2, 3], {}])
def test_a_value_that_is_not_a_number_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match="does not hold a color number"):
        _field("color", value).value_as_color()


@pytest.mark.parametrize("type_", ["bool", "text", "number", "slider", "select"])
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
