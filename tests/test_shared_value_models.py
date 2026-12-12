"""Tests for the model of a value that scripts share."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import ResponseModel, SharedValue
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    SharedValue: {
        "owner": "owner",
        "key": "key",
        "type": "type",
        "value": "value",
        "age_ms": "ageMs",
    }
}


def _entry(type_: str, value: Any, **more: Any) -> dict[str, Any]:
    return {"owner": "weather", "key": "k", "type": type_, "value": value, **more} | {
        "ageMs": 3200
    }


def _parse(text: str) -> SharedValue:
    return SharedValue.model_validate_json(text)


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize(
    ("type_", "value"),
    [("int", 7), ("real", 21.5), ("bool", True), ("string", "C")],
)
def test_the_four_types_are_read(type_: str, value: Any) -> None:
    entry = _parse(json.dumps(_entry(type_, value)))

    assert entry.owner == "weather"
    assert entry.key == "k"
    assert entry.type == type_
    assert entry.value == value
    assert type(entry.value) is type(value)
    assert entry.age_ms == 3200


@pytest.mark.parametrize("value", [True, False])
def test_a_bool_is_not_read_as_a_number(value: bool) -> None:
    assert _parse(json.dumps(_entry("bool", value))).value is value


@pytest.mark.parametrize("text", ["0", "1"])
def test_a_number_is_not_read_as_a_bool(text: str) -> None:
    entry = _parse(f'{{"owner":"a","key":"k","type":"int","value":{text},"ageMs":1}}')

    assert type(entry.value) is int


def test_a_float_that_is_written_with_a_fraction_stays_a_float() -> None:
    entry = _parse('{"owner":"a","key":"k","type":"real","value":2.0,"ageMs":1}')

    assert type(entry.value) is float


def test_a_real_that_the_clock_wrote_as_a_whole_number_is_an_int() -> None:
    entry = _parse('{"owner":"a","key":"k","type":"real","value":2,"ageMs":1}')

    assert entry.type == "real"
    assert type(entry.value) is int


def test_a_real_that_is_not_finite_has_a_null_value() -> None:
    entry = _parse('{"owner":"a","key":"k","type":"real","value":null,"ageMs":1}')

    assert entry.value is None
    assert "value" in entry.model_fields_set


def test_a_missing_value_is_none() -> None:
    entry = _parse('{"owner":"a","key":"k","type":"int","ageMs":1}')

    assert entry.value is None
    assert "value" not in entry.model_fields_set


@pytest.mark.parametrize("value", ["", "x" * 1000, "Grüße 😀"])
def test_a_text_is_kept(value: str) -> None:
    assert _parse(json.dumps(_entry("string", value))).value == value


def test_a_type_that_is_not_known_is_kept() -> None:
    entry = _parse(json.dumps(_entry("blob", "x")))

    assert entry.type == "blob"


def test_an_answer_is_read_completely() -> None:
    answer = _entry("real", 1.5)
    dumped = _parse(json.dumps(answer)).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )

    assert dumped == answer
    assert unknown_fields(_parse(json.dumps(answer))) == []


def test_an_unknown_field_is_kept() -> None:
    entry = _parse(json.dumps(_entry("int", 1, unit="W")))

    assert entry.model_extra == {"unit": "W"}
    assert unknown_fields(entry) == ["unit"]


@pytest.mark.parametrize("age", ["1.5", "null", '"x"'])
def test_an_age_that_is_not_a_number_of_milliseconds_fails(age: str) -> None:
    with pytest.raises(ValueError, match="ageMs"):
        _parse(f'{{"owner":"a","key":"k","type":"int","value":1,"ageMs":{age}}}')


def test_a_missing_age_fails() -> None:
    with pytest.raises(ValueError, match="ageMs"):
        _parse('{"owner":"a","key":"k","type":"int","value":1}')


@pytest.mark.parametrize("value", ["[1]", '{"a":1}'])
def test_a_value_that_is_no_single_value_fails(value: str) -> None:
    with pytest.raises(ValueError, match="value"):
        _parse(f'{{"owner":"a","key":"k","type":"int","value":{value},"ageMs":1}}')


def test_a_missing_owner_key_or_type_fails() -> None:
    for name in ("owner", "key", "type"):
        entry = {"owner": "a", "key": "k", "type": "int", "value": 1, "ageMs": 1}
        del entry[name]
        with pytest.raises(ValueError, match=name):
            _parse(json.dumps(entry))


def test_an_empty_list_is_read_by_the_list_parser() -> None:
    from awtrixng._requests.base import list_parser

    assert list_parser(SharedValue)(200, {}, b"[]") == []


def test_the_order_of_the_answer_is_kept() -> None:
    from awtrixng._requests.base import list_parser

    text = json.dumps([_entry("int", 1, key="b"), _entry("int", 2, key="a")])

    keys = [item.key for item in list_parser(SharedValue)(200, {}, text.encode())]

    assert keys == ["b", "a"]
