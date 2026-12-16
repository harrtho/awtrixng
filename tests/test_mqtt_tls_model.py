"""Tests for the model of the state of the MQTT trust."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import MqttTlsState, ResponseModel

_MARK = "MARKER-8842-vt"
_FINGERPRINT = "ab" * 32


def test_the_model_is_exported() -> None:
    assert "MqttTlsState" in awtrixng.__all__


def test_the_model_is_a_response_model() -> None:
    assert issubclass(MqttTlsState, ResponseModel)


def test_the_model_has_exactly_the_documented_fields() -> None:
    assert list(MqttTlsState.model_fields) == ["ca", "pending"]


@pytest.mark.parametrize("ca", ["public", "uploaded", "unusable"])
def test_the_answer_of_a_clock_without_a_refused_broker_is_read(ca: str) -> None:
    state = MqttTlsState.model_validate({"ca": ca, "pending": None})

    assert state.ca == ca
    assert state.pending is None
    assert state.model_extra == {}


def test_the_fingerprint_of_a_refused_broker_is_read() -> None:
    state = MqttTlsState.model_validate({"ca": "public", "pending": _FINGERPRINT})

    assert state.pending == _FINGERPRINT


def test_a_value_of_ca_that_is_not_known_is_kept_as_a_text() -> None:
    assert MqttTlsState.model_validate({"ca": "later", "pending": None}).ca == "later"


def test_the_form_of_the_fingerprint_is_left_to_the_clock() -> None:
    assert MqttTlsState.model_validate({"ca": "public", "pending": ""}).pending == ""
    short = MqttTlsState.model_validate({"ca": "public", "pending": "AB"})
    assert short.pending == "AB"


@pytest.mark.parametrize("key", ["ca", "pending"])
def test_both_keys_are_required_also_pending(key: str) -> None:
    data = {k: v for k, v in {"ca": "public", "pending": None}.items() if k != key}

    with pytest.raises(ValidationError):
        MqttTlsState.model_validate(data)


@pytest.mark.parametrize(
    "data",
    [
        {"ca": None, "pending": None},
        {"ca": 1, "pending": None},
        {"ca": True, "pending": None},
        {"ca": ["public"], "pending": None},
        {"ca": "public", "pending": 5},
        {"ca": "public", "pending": True},
        {"ca": "public", "pending": [_FINGERPRINT]},
    ],
)
def test_a_value_of_another_type_is_refused(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        MqttTlsState.model_validate(data)


def test_unknown_keys_are_kept_in_the_extra_data() -> None:
    state = MqttTlsState.model_validate({"ca": "public", "pending": None, "later": 1})

    assert state.model_extra == {"later": 1}


@pytest.mark.parametrize(
    "data",
    [
        {"ca": "public", "pending": [_MARK]},
        {"ca": "public", "pending": {"a": _MARK}},
        {"ca": [_MARK], "pending": None},
        {"ca": 5, "pending": f"{_MARK}-x"},
    ],
)
def test_an_error_of_the_validation_shows_no_value(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as error:
        MqttTlsState.model_validate(data)

    text = str(error.value)
    assert _MARK not in text
    assert "input_value" not in text
