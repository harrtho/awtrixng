"""Tests for ``SystemUpdate``, the changes of the system configuration."""

import copy
import json
import pickle
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import RequestModel, SystemConfig, SystemUpdate
from tests.test_system_model import _SAMPLES, _WIRE_NAMES

# A text that is no real secret, and that no other value of a test contains.
_MARK = "MARKER-7731-xq"
_SECRET_FIELDS = ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]
_PLAIN = [name for name in _WIRE_NAMES if name not in _SECRET_FIELDS]
_LITERALS = {
    "panel_start": ["topLeft", "topRight", "bottomLeft", "bottomRight"],
    "panel_wiring": ["rows", "columns"],
    "panel_color_order": ["rgb", "rbg", "grb", "gbr", "brg", "bgr"],
}
_SAMPLE_OF = {**_SAMPLES, "panel_start": "topLeft", "panel_wiring": "rows"}
_SAMPLE_OF["panel_color_order"] = "grb"


def _make(fields: dict[str, Any]) -> SystemUpdate:
    """Build an update from fields that are named by a variable."""
    return SystemUpdate(**fields)


def _dump(update: SystemUpdate) -> dict[str, Any]:
    return update.model_dump(mode="json", by_alias=True, exclude_unset=True)


def test_is_a_request_model() -> None:
    assert issubclass(SystemUpdate, RequestModel)


def test_has_the_fields_of_the_config_and_no_others() -> None:
    assert list(SystemUpdate.model_fields) == list(SystemConfig.model_fields)
    assert set(SystemUpdate.model_fields) == set(_WIRE_NAMES)


@pytest.mark.parametrize(("name", "wire"), _WIRE_NAMES.items())
def test_every_field_has_its_wire_name(name: str, wire: str) -> None:
    assert SystemUpdate.model_fields[name].alias in (None, wire)
    update = (
        _make({name: f"{_MARK}-secret"})
        if name in _SECRET_FIELDS
        else _make({name: _SAMPLE_OF[name]})
    )

    assert list(_dump(update)) == [wire]


@pytest.mark.parametrize(("name", "wire"), _WIRE_NAMES.items())
def test_a_field_can_be_given_by_its_wire_name_too(name: str, wire: str) -> None:
    value = f"{_MARK}-secret" if name in _SECRET_FIELDS else _SAMPLE_OF[name]

    assert _make({wire: value}).model_fields_set == {name}


def test_nothing_is_set_by_default_and_no_field_is_required() -> None:
    update = SystemUpdate()

    assert update.model_fields_set == set()
    assert _dump(update) == {}


@pytest.mark.parametrize("name", _PLAIN)
def test_none_is_refused_for_every_field(name: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _make({name: None})


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_none_is_refused_for_a_secret(name: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _make({name: None})


@pytest.mark.parametrize(
    "key", ["wifiPas", "mqttHots", "authPassword", "scriptHostkey", "wifi", "zzz", ""]
)
def test_an_unknown_key_is_refused_also_a_typo(key: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _make({key: "x"})


def test_an_unknown_key_that_looks_like_a_secret_is_refused_without_its_value() -> None:
    with pytest.raises(ValidationError) as caught:
        _make({"wifiPas": f"{_MARK}-typo"})

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


_NOT_STRINGS: list[Any] = [5, 1.5, True, [], {}, b"x"]
_NOT_BOOLS: list[Any] = [0, 1, "", "true", "false", "yes", 1.0, []]
_NOT_INTS: list[Any] = [1.0, 1.5, "1", "", True, False, [], b"1"]
_NOT_FLOATS: list[Any] = ["1.5", "", True, False, [], b"1"]


def _fields(sample: Any) -> list[str]:
    return [name for name in _PLAIN if type(_SAMPLE_OF[name]) is type(sample)]


@pytest.mark.parametrize("value", _NOT_STRINGS)
def test_a_text_field_takes_only_a_str(value: Any) -> None:
    for name in _fields("text"):
        if name in _LITERALS:
            continue
        with pytest.raises(ValidationError):
            _make({name: value})


@pytest.mark.parametrize("value", _NOT_BOOLS)
def test_a_switch_takes_only_a_bool(value: Any) -> None:
    for name in _fields(True):
        with pytest.raises(ValidationError):
            _make({name: value})


@pytest.mark.parametrize("value", _NOT_INTS)
def test_a_whole_number_takes_only_an_int(value: Any) -> None:
    for name in _fields(7):
        with pytest.raises(ValidationError):
            _make({name: value})


@pytest.mark.parametrize("value", _NOT_FLOATS)
def test_a_decimal_takes_only_a_number(value: Any) -> None:
    for name in _fields(1.5):
        with pytest.raises(ValidationError):
            _make({name: value})


def test_a_decimal_takes_a_whole_number_and_it_stays_a_number() -> None:
    update = SystemUpdate(temp_offset=3, ldr_gamma=2)

    assert _dump(update) == {"tempOffset": 3.0, "ldrGamma": 2.0}


@pytest.mark.parametrize(("name", "words"), _LITERALS.items())
def test_a_panel_field_takes_the_words_of_the_clock(
    name: str, words: list[str]
) -> None:
    for word in words:
        assert _dump(_make({name: word})) == {_WIRE_NAMES[name]: word}
    for bad in ["", "diagonal", words[0].upper(), words[0].lower() + " "]:
        if bad in words:
            continue
        with pytest.raises(ValidationError):
            _make({name: bad})


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize("value", [5, 1.5, True, [], b"x"])
def test_a_secret_takes_a_str_or_a_secret_str_only(name: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        _make({name: value})


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_a_secret_is_held_as_a_secret_str_from_either_form(name: str) -> None:
    from_text = _make({name: f"{_MARK}-a"})
    from_secret = _make({name: SecretStr(f"{_MARK}-a")})

    for update in (from_text, from_secret):
        value = getattr(update, name)
        assert isinstance(value, SecretStr)
        assert value.get_secret_value() == f"{_MARK}-a"


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize("empty", ["", SecretStr("")], ids=["str", "secret"])
def test_an_empty_secret_is_refused_with_the_field_and_no_value(
    name: str, empty: Any
) -> None:
    with pytest.raises(ValidationError) as caught:
        _make({name: empty})

    text = str(caught.value)
    assert name in text
    assert "keeps the stored secret" in text
    assert "cannot be cleared" in text


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_mask_of_a_secret_is_refused_as_a_secret(name: str) -> None:
    with pytest.raises(ValidationError, match="mask of a secret"):
        _make({name: "**********"})


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_errors_of_an_empty_secret_hold_a_mask_as_the_input(
    name: str,
) -> None:
    with pytest.raises(ValidationError) as caught:
        _make({name: ""})

    (error,) = caught.value.errors()
    assert error["loc"] == (name,)
    assert error["input"] == "**********"
    assert str(caught.value).count("input_value") == 0


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_secret_is_masked_everywhere_but_in_the_request(name: str) -> None:
    update = _make({name: f"{_MARK}-a"})
    wire = _WIRE_NAMES[name]

    shown = [
        repr(update),
        str(update),
        str(update.model_dump()),
        str(update.model_dump(by_alias=True)),
        update.model_dump_json(),
        update.model_dump_json(by_alias=True),
        json.dumps(_dump(update)),
        repr(update.model_copy()),
        repr(copy.deepcopy(update)),
        repr(pickle.loads(pickle.dumps(update))),
    ]
    assert not any(_MARK in text for text in shown)
    assert _dump(update)[wire] == "**********"


def test_a_copy_is_validated_again() -> None:
    update = SystemUpdate(hostname="clock")

    assert update.model_copy(update={"web_port": 80}).web_port == 80
    with pytest.raises(ValidationError):
        update.model_copy(update={"web_port": "80"})
    with pytest.raises(ValidationError):
        update.model_copy(update={"wifi_pass": ""})
    with pytest.raises(ValidationError):
        update.model_copy(update={"zzz": 1})


def test_an_assignment_is_validated() -> None:
    update = SystemUpdate()

    update.mqtt_port = 1883
    with pytest.raises(ValidationError):
        update.mqtt_port = "1883"  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        update.mqtt_pass = ""
    update.mqtt_pass = f"{_MARK}-a"
    assert isinstance(update.mqtt_pass, SecretStr)
    assert update.model_fields_set == {"mqtt_port", "mqtt_pass"}


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_validators_are_idempotent(name: str) -> None:
    update = _make({name: f"{_MARK}-a"})

    again = update.model_copy(update={name: getattr(update, name)})

    assert getattr(again, name).get_secret_value() == f"{_MARK}-a"
    assert update.model_copy(update={}) == update


def test_a_dump_that_was_made_with_the_mask_cannot_be_read_back_as_the_secret() -> None:
    update = SystemUpdate(wifi_pass=f"{_MARK}-a", hostname="clock")

    with pytest.raises(ValidationError, match="mask of a secret"):
        SystemUpdate.model_validate(_dump(update))


def test_the_pin_names_have_the_spelling_of_the_clock() -> None:
    update = SystemUpdate(pin_i2c_sda=1, pin_i2s_bclk=2, pin_df_rx=3)

    assert _dump(update) == {"pinI2cSda": 1, "pinI2sBclk": 2, "pinDfRx": 3}


@pytest.mark.parametrize(
    "name",
    ["temp_offset", "hum_offset", "battery_divider_ratio", "ldr_factor", "ldr_gamma"],
)
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_a_decimal_that_is_nan_or_infinite_is_refused_without_its_value(
    name: str, value: float
) -> None:
    with pytest.raises(ValidationError) as caught:
        _make({name: value})

    assert "finite" in str(caught.value)
    assert "input_value" not in str(caught.value)
