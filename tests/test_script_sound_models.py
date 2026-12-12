"""Tests for the models of the sounds in the folder of a script."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import ResponseModel, ScriptSound, ScriptSoundList
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    ScriptSound: {"name": "name", "size": "size", "sha256": "sha256"},
    ScriptSoundList: {
        "files": "files",
        "used_bytes": "usedBytes",
        "total_bytes": "totalBytes",
    },
}

_HASH = "ade453b6d5fc720acc24dd0602d5b5e086f56cb7c50190f4641a76d14014ce3a"
_ANSWER: dict[str, Any] = {
    "files": [
        {"name": "boost.mp3", "size": 834, "sha256": _HASH},
        {"name": "ding.mp3", "size": 3, "sha256": "0" * 64},
    ],
    "usedBytes": 950,
    "totalBytes": 8388608,
}


def _parse(answer: object) -> ScriptSoundList:
    return ScriptSoundList.model_validate_json(json.dumps(answer))


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


def test_an_answer_is_read_completely() -> None:
    sounds = _parse(_ANSWER)

    assert unknown_fields(sounds) == []
    assert sounds.model_dump(mode="json", by_alias=True, exclude_unset=True) == _ANSWER


def test_the_sounds_keep_their_order_and_the_ending_of_their_names() -> None:
    sounds = _parse(_ANSWER)

    assert [sound.name for sound in sounds.files] == ["boost.mp3", "ding.mp3"]
    assert sounds.files[0].size == 834
    assert sounds.files[0].sha256 == _HASH
    assert sounds.used_bytes == 950
    assert sounds.total_bytes == 8388608


def test_a_script_without_sounds_gives_an_empty_list() -> None:
    sounds = _parse({"files": [], "usedBytes": 116, "totalBytes": 8388608})

    assert sounds.files == []


def test_the_list_of_files_is_required() -> None:
    with pytest.raises(ValidationError):
        _parse({"usedBytes": 1, "totalBytes": 2})


@pytest.mark.parametrize("files", [None, {}, "x", 1])
def test_files_that_are_no_list_are_refused(files: object) -> None:
    with pytest.raises(ValidationError):
        _parse({"files": files})


@pytest.mark.parametrize("field", ["name", "size", "sha256"])
@pytest.mark.parametrize("missing", [True, False])
def test_a_missing_and_a_null_field_of_a_sound_are_both_none(
    field: str, missing: bool
) -> None:
    entry: dict[str, Any] = {"name": "a.mp3", "size": 1, "sha256": _HASH}
    if missing:
        del entry[field]
    else:
        entry[field] = None

    sound = _parse({"files": [entry]}).files[0]

    assert getattr(sound, field) is None
    assert (field in sound.model_fields_set) is (not missing)


@pytest.mark.parametrize("field", ["used_bytes", "total_bytes"])
def test_the_storage_is_none_if_the_clock_sends_none(field: str) -> None:
    assert getattr(_parse({"files": []}), field) is None


def test_the_hash_stays_a_plain_text() -> None:
    sound = _parse({"files": [{"name": "a.mp3", "sha256": "ABC"}]}).files[0]

    assert sound.sha256 == "ABC"


def test_a_size_that_is_no_number_is_refused() -> None:
    with pytest.raises(ValidationError):
        _parse({"files": [{"name": "a.mp3", "size": "big"}]})


def test_unknown_fields_are_kept() -> None:
    sounds = _parse(
        {"files": [{"name": "a.mp3", "more": 1}], "extra": True, "totalBytes": 2}
    )

    assert unknown_fields(sounds) == ["extra", "more"]
