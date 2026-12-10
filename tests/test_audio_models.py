"""Tests for the models of the audio state."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    AudioGroupState,
    AudioState,
    Melody,
    MelodyList,
    Mp3File,
    Mp3List,
    Mp3Script,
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
    Melody: {
        "name": "name",
        "rtttl": "rtttl",
        "size_bytes": "bytes",
        "notes": "notes",
        "duration_ms": "durationMs",
        "valid": "valid",
        "error": "error",
        "index": "index",
    },
    MelodyList: {
        "melodies": "melodies",
        "used_bytes": "usedBytes",
        "total_bytes": "totalBytes",
    },
    Mp3File: {"name": "name", "size": "size"},
    Mp3Script: {
        "name": "name",
        "title": "title",
        "orphan": "orphan",
        "files": "files",
    },
    Mp3List: {
        "files": "files",
        "scripts": "scripts",
        "used_bytes": "usedBytes",
        "total_bytes": "totalBytes",
    },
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


_MELODY: dict[str, Any] = {
    "name": "doorbell",
    "rtttl": "doorbell:d=4,o=5,b=100:e,c",
    "bytes": 26,
    "notes": 2,
    "durationMs": 1200,
    "valid": True,
}


def _parse_melodies(answer: object) -> MelodyList:
    return MelodyList.model_validate_json(json.dumps(answer))


def test_a_melody_is_read_with_the_bytes_as_size() -> None:
    melody = Melody.model_validate_json(json.dumps(_MELODY))

    assert melody.name == "doorbell"
    assert melody.rtttl == "doorbell:d=4,o=5,b=100:e,c"
    assert melody.size_bytes == 26
    assert melody.notes == 2
    assert melody.duration_ms == 1200
    assert melody.valid is True
    assert melody.error is None
    assert melody.index is None
    assert unknown_fields(melody) == []


def test_a_melody_can_be_built_by_the_name_of_its_size() -> None:
    assert Melody(size_bytes=26).size_bytes == 26


def test_a_melody_is_read_completely() -> None:
    melody = Melody.model_validate_json(json.dumps(_MELODY))

    dumped = melody.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == _MELODY


def test_an_invalid_melody_is_read_with_its_error_and_index() -> None:
    answer = {
        **_MELODY,
        "notes": 0,
        "durationMs": 0,
        "valid": False,
        "error": "'z' is not a note",
        "index": 17,
    }

    melody = Melody.model_validate_json(json.dumps(answer))

    assert melody.valid is False
    assert melody.error == "'z' is not a note"
    assert melody.index == 17
    assert unknown_fields(melody) == []


def test_a_melody_without_keys_has_no_value() -> None:
    melody = Melody.model_validate_json("{}")

    assert melody.model_fields_set == set()
    assert [getattr(melody, name) for name in Melody.model_fields] == [None] * 8


def test_a_null_and_a_missing_key_differ_in_the_fields_set() -> None:
    nulled = Melody.model_validate_json('{"bytes": null, "error": null}')

    assert nulled.size_bytes is None
    assert nulled.model_fields_set == {"size_bytes", "error"}


def test_an_unknown_key_of_a_melody_is_kept() -> None:
    melody = Melody.model_validate_json(json.dumps({**_MELODY, "tempo": 100}))

    assert melody.model_extra == {"tempo": 100}
    assert unknown_fields(melody) == ["tempo"]


def test_a_list_of_melodies_is_read_with_its_storage() -> None:
    answer = {"melodies": [_MELODY], "usedBytes": 41216, "totalBytes": 1048576}

    result = _parse_melodies(answer)

    assert result.melodies == [Melody.model_validate_json(json.dumps(_MELODY))]
    assert result.used_bytes == 41216
    assert result.total_bytes == 1048576
    assert unknown_fields(result) == []


def test_an_empty_list_of_melodies_is_read() -> None:
    result = _parse_melodies({"melodies": [], "usedBytes": 16, "totalBytes": 8388608})

    assert result.melodies == []


def test_an_unknown_key_of_the_list_is_kept() -> None:
    result = _parse_melodies({"melodies": [], "free": 3})

    assert result.model_extra == {"free": 3}
    assert unknown_fields(result) == ["free"]


def test_the_storage_numbers_of_a_list_can_be_missing_or_null() -> None:
    missing = _parse_melodies({"melodies": []})
    nulled = _parse_melodies({"melodies": [], "usedBytes": None})

    assert missing.used_bytes is None
    assert missing.model_fields_set == {"melodies"}
    assert nulled.used_bytes is None
    assert nulled.model_fields_set == {"melodies", "used_bytes"}


@pytest.mark.parametrize("answer", [{}, {"usedBytes": 1}, {"melodies": None}])
def test_a_list_without_melodies_is_refused(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _parse_melodies(answer)


_MP3_ANSWER: dict[str, Any] = {
    "files": [{"name": "ding.mp3", "size": 40118}],
    "scripts": [
        {
            "name": "awtrix-gp",
            "title": "AWTRIX GP",
            "orphan": False,
            "files": [{"name": "boost.mp3", "size": 20411}],
        }
    ],
    "usedBytes": 176128,
    "totalBytes": 13107200,
}


def _parse_mp3s(answer: object) -> Mp3List:
    return Mp3List.model_validate_json(json.dumps(answer))


def test_the_mp3_files_are_read_with_their_scripts_and_storage() -> None:
    result = _parse_mp3s(_MP3_ANSWER)

    assert result.files == [Mp3File(name="ding.mp3", size=40118)]
    assert result.used_bytes == 176128
    assert result.total_bytes == 13107200
    assert result.scripts is not None
    script = result.scripts[0]
    assert (script.name, script.title, script.orphan) == (
        "awtrix-gp",
        "AWTRIX GP",
        False,
    )
    assert script.files == [Mp3File(name="boost.mp3", size=20411)]
    assert unknown_fields(result) == []


def test_the_mp3_answer_is_read_completely() -> None:
    dumped = _parse_mp3s(_MP3_ANSWER).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )

    assert dumped == _MP3_ANSWER


def test_an_empty_clock_has_no_mp3_files() -> None:
    result = _parse_mp3s(
        {"files": [], "scripts": [], "usedBytes": 16, "totalBytes": 8388608}
    )

    assert result.files == []
    assert result.scripts == []


def test_the_other_keys_of_the_mp3_list_can_be_missing_or_null() -> None:
    missing = _parse_mp3s({"files": []})
    nulled = _parse_mp3s({"files": [], "scripts": None, "usedBytes": None})

    assert missing.scripts is None
    assert missing.used_bytes is None
    assert missing.model_fields_set == {"files"}
    assert nulled.scripts is None
    assert nulled.model_fields_set == {"files", "scripts", "used_bytes"}


@pytest.mark.parametrize("answer", [{}, {"scripts": []}, {"files": None}])
def test_an_answer_without_files_is_refused(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _parse_mp3s(answer)


def test_an_orphan_script_and_a_file_without_keys_are_read() -> None:
    result = _parse_mp3s({"files": [{}], "scripts": [{"name": "old", "orphan": True}]})

    assert result.files[0].model_fields_set == set()
    assert result.scripts is not None
    assert result.scripts[0].orphan is True
    assert result.scripts[0].files is None


def test_unknown_keys_of_the_mp3_models_are_kept() -> None:
    result = _parse_mp3s(
        {
            "files": [{"name": "a.mp3", "size": 1, "added": 5}],
            "scripts": [{"name": "s", "version": 2, "files": []}],
            "free": 3,
        }
    )

    assert result.model_extra == {"free": 3}
    assert result.files[0].model_extra == {"added": 5}
    assert result.scripts is not None
    assert result.scripts[0].model_extra == {"version": 2}
    assert unknown_fields(result) == ["free", "added", "version"]
