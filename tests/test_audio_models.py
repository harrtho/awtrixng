"""Tests for the models of the audio state."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    AudioGroupState,
    AudioState,
    RadioState,
    RadioStation,
    ResponseModel,
)
from tests.answers import AUDIO_STATE, IDLE_AUDIO_STATE
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    AudioState: {
        "radio": "radio",
        "app": "app",
        "alert": "alert",
        "stations": "stations",
    },
    RadioState: {
        "playing": "playing",
        "station": "station",
        "title": "title",
        "error": "error",
        "underruns": "underruns",
        "decode_us": "decodeUs",
        "starved_ms": "starvedMs",
        "buffer_bytes": "bufferBytes",
    },
    AudioGroupState: {"playing": "playing", "name": "name", "error": "error"},
    RadioStation: {"name": "name", "url": "url"},
}


def _parse(answer: object) -> AudioState:
    return AudioState.model_validate_json(json.dumps(answer))


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", [AUDIO_STATE, IDLE_AUDIO_STATE])
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", [AUDIO_STATE, IDLE_AUDIO_STATE])
def test_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_state_of_a_playing_clock_is_read() -> None:
    state = _parse(AUDIO_STATE)

    assert state.radio == RadioState(
        playing=True,
        station="Example One",
        title="A Song",
        error="",
        underruns=3,
        decode_us=1250,
        starved_ms=40,
        buffer_bytes=16384,
    )
    assert state.app == AudioGroupState(playing=True, name="chime", error="")
    assert state.alert == AudioGroupState(playing=False, name="", error="no decoder")
    assert state.stations == [
        RadioStation(name="Example One", url="http://one.example.invalid/stream"),
        RadioStation(name="Example Two", url="https://two.example.invalid/live.mp3"),
    ]


def test_state_of_an_idle_clock_is_read() -> None:
    state = _parse(IDLE_AUDIO_STATE)

    assert state.radio is not None
    assert state.radio.playing is False
    assert state.radio.station == ""
    assert state.radio.underruns == 0
    assert state.app == AudioGroupState(playing=False, name="", error="")
    assert state.stations == []


def test_an_empty_object_is_read_with_no_value() -> None:
    state = _parse({})

    assert state.model_fields_set == set()
    assert [getattr(state, name) for name in AudioState.model_fields] == [None] * 4


@pytest.mark.parametrize("key", ["radio", "app", "alert"])
def test_nested_object_can_be_empty(key: str) -> None:
    state = _parse({key: {}})

    nested = getattr(state, key)
    assert nested is not None
    assert nested.model_fields_set == set()


def test_missing_keys_stay_unset() -> None:
    state = _parse({"radio": {"playing": True}, "stations": [{"name": "A"}]})

    assert state.model_fields_set == {"radio", "stations"}
    assert state.radio is not None
    assert state.radio.model_fields_set == {"playing"}
    assert state.radio.station is None
    assert state.app is None
    assert state.stations == [RadioStation(name="A")]
    assert state.stations[0].url is None


def test_unknown_keys_are_kept_in_model_extra() -> None:
    state = _parse(
        {
            **AUDIO_STATE,
            "newKey": 1,
            "radio": {**AUDIO_STATE["radio"], "newRadio": "x"},
            "app": {"newApp": True},
            "stations": [{"name": "A", "url": "u", "genre": "jazz"}],
        }
    )

    assert state.model_extra == {"newKey": 1}
    assert state.radio is not None
    assert state.radio.model_extra == {"newRadio": "x"}
    assert state.app is not None
    assert state.app.model_extra == {"newApp": True}
    assert state.stations is not None
    assert state.stations[0].model_extra == {"genre": "jazz"}
    assert sorted(unknown_fields(state)) == ["genre", "newApp", "newKey", "newRadio"]


@pytest.mark.parametrize("key", ["radio", "app", "alert", "stations"])
def test_null_is_read_as_none(key: str) -> None:
    state = _parse({key: None})

    assert getattr(state, key) is None
    assert state.model_fields_set == {key}


def test_null_fields_of_nested_objects_are_read_as_none() -> None:
    state = _parse({"radio": {"playing": None, "bufferBytes": None}})

    assert state.radio == RadioState()
    assert state.radio is not None
    assert state.radio.model_fields_set == {"playing", "buffer_bytes"}


@pytest.mark.parametrize(
    "answer",
    [
        {"radio": []},
        {"radio": "x"},
        {"radio": {"playing": "banana"}},
        {"radio": {"underruns": "many"}},
        {"radio": {"decodeUs": []}},
        {"radio": {"station": {}}},
        {"app": {"name": []}},
        {"alert": {"playing": {}}},
        {"alert": 1},
        {"stations": {}},
        {"stations": "x"},
        {"stations": [1]},
        {"stations": ["x"]},
        {"stations": [{"name": []}]},
        {"stations": [{"url": {}}]},
    ],
)
def test_wrong_types_are_rejected(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _parse(answer)


@pytest.mark.parametrize("text", ["[]", "1", '"x"', "null", "{"])
def test_other_json_than_an_object_is_rejected(text: str) -> None:
    with pytest.raises(ValidationError):
        AudioState.model_validate_json(text)


def test_the_url_of_a_station_is_not_in_the_repr() -> None:
    station = RadioStation(name="Example", url="http://secret.example.invalid/tok")

    assert "secret" not in repr(station)
    assert "tok" not in repr(station)
    assert "Example" in repr(station)
    assert station.url == "http://secret.example.invalid/tok"


def test_the_url_of_a_station_is_not_in_the_repr_of_the_state() -> None:
    assert "example.invalid" not in repr(_parse(AUDIO_STATE))
