"""Tests for the model of the speech voice."""

import json
import pickle
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import ResponseModel, SpeechVoice
from tests.unknown_fields import unknown_fields

# A text that is no real value, and that no other value of a test holds.
_MARK = "SPEECHMARK-2290-xr"
_UPLOADED: dict[str, Any] = {
    "name": "example-voice",
    "language": "en",
    "version": "1.2",
    "bytes": 123456,
    "uploaded": True,
    "maxBytes": 2000000,
}


def _parse(answer: object) -> SpeechVoice:
    return SpeechVoice.model_validate_json(json.dumps(answer))


def test_the_model_is_a_response_model_and_is_exported() -> None:
    assert issubclass(SpeechVoice, ResponseModel)
    assert "SpeechVoice" in awtrixng.__all__


def test_every_field_has_its_wire_name() -> None:
    names = {name: field.alias for name, field in SpeechVoice.model_fields.items()}

    assert names == {
        "name": "name",
        "max_bytes": "maxBytes",
        "language": "language",
        "version": "version",
        "size_bytes": "bytes",
        "uploaded": "uploaded",
    }


def test_an_uploaded_voice_is_read() -> None:
    voice = _parse(_UPLOADED)

    assert voice.name == "example-voice"
    assert voice.language == "en"
    assert voice.version == "1.2"
    assert voice.size_bytes == 123456
    assert voice.uploaded is True
    assert voice.max_bytes == 2000000
    assert unknown_fields(voice) == []


def test_the_answer_is_read_completely() -> None:
    dumped = _parse(_UPLOADED).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )

    assert dumped == _UPLOADED


def test_a_built_in_voice_is_read() -> None:
    voice = _parse({**_UPLOADED, "uploaded": False})

    assert voice.uploaded is False


def test_a_voice_that_is_not_there_gives_only_the_limit() -> None:
    voice = _parse({"name": None, "maxBytes": 2000000})

    assert voice.name is None
    assert voice.max_bytes == 2000000
    assert voice.language is None
    assert voice.version is None
    assert voice.size_bytes is None
    assert voice.uploaded is None
    assert voice.model_fields_set == {"name", "max_bytes"}


def test_an_empty_version_is_kept_as_it_is() -> None:
    voice = _parse({**_UPLOADED, "version": ""})

    assert voice.version == ""


@pytest.mark.parametrize("key", ["language", "version", "bytes", "uploaded"])
def test_a_missing_key_stays_unset_and_a_null_is_set(key: str) -> None:
    data = dict(_UPLOADED)
    del data[key]
    missing = _parse(data)
    null = _parse({**_UPLOADED, key: None})

    assert key.replace("bytes", "size_bytes") not in missing.model_fields_set
    assert key.replace("bytes", "size_bytes") in null.model_fields_set
    assert getattr(null, key.replace("bytes", "size_bytes")) is None


@pytest.mark.parametrize("key", ["name", "maxBytes"])
def test_a_missing_name_or_limit_is_an_error(key: str) -> None:
    data = dict(_UPLOADED)
    del data[key]

    with pytest.raises(ValidationError):
        _parse(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"name": 5},
        {"name": ["x"]},
        {"maxBytes": "2000000"},
        {"maxBytes": 1.5},
        {"maxBytes": True},
        {"maxBytes": None},
        {"language": 1},
        {"version": 1.2},
        {"bytes": "1"},
        {"bytes": False},
        {"uploaded": 1},
        {"uploaded": "true"},
    ],
)
def test_a_value_of_another_type_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _parse({**_UPLOADED, **changes})


def test_a_field_can_be_read_by_its_python_name() -> None:
    voice = SpeechVoice.model_validate({"name": None, "max_bytes": 5, "size_bytes": 3})

    assert voice.max_bytes == 5
    assert voice.size_bytes == 3


def test_unknown_keys_are_kept_in_model_extra() -> None:
    voice = _parse({**_UPLOADED, "newKey": 1})

    assert voice.model_extra == {"newKey": 1}
    assert unknown_fields(voice) == ["newKey"]


def test_the_errors_of_the_validation_show_no_value() -> None:
    data = {**_UPLOADED, "name": 5, "language": f"{_MARK}-x", "uploaded": _MARK}
    data["maxBytes"] = f"{_MARK}-limit"

    with pytest.raises(ValidationError) as caught:
        _parse(data)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert all(_MARK not in str(error.get("msg")) for error in caught.value.errors())


def test_the_model_can_be_copied_and_pickled() -> None:
    voice = _parse(_UPLOADED)

    assert pickle.loads(pickle.dumps(voice)) == voice
    assert voice.model_copy() == voice
