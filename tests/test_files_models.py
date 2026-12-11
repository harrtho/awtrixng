"""Tests for the models of the file list."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import FileList, ResponseModel, StoredFile
from tests.unknown_fields import unknown_fields

_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    StoredFile: {"name": "name", "size": "size"},
    FileList: {
        "files": "files",
        "used_bytes": "usedBytes",
        "total_bytes": "totalBytes",
    },
}
_ANSWER: dict[str, Any] = {
    "files": [{"name": "1234.gif", "size": 43}, {"name": "a.jpg", "size": 150}],
    "usedBytes": 8609,
    "totalBytes": 8388608,
}


def _parse(answer: object) -> FileList:
    return FileList.model_validate_json(json.dumps(answer))


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


def test_a_list_is_read_with_its_storage() -> None:
    result = _parse(_ANSWER)

    assert result.files == [
        StoredFile(name="1234.gif", size=43),
        StoredFile(name="a.jpg", size=150),
    ]
    assert result.used_bytes == 8609
    assert result.total_bytes == 8388608
    assert unknown_fields(result) == []


def test_the_answer_is_read_completely() -> None:
    dumped = _parse(_ANSWER).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == _ANSWER


def test_the_order_of_the_clock_is_kept() -> None:
    result = _parse({"files": [{"name": "c"}, {"name": "a"}, {"name": "b"}]})

    assert [file.name for file in result.files] == ["c", "a", "b"]


def test_an_empty_folder_has_no_files() -> None:
    result = _parse({"files": [], "usedBytes": 16, "totalBytes": 8388608})

    assert result.files == []


def test_the_storage_numbers_can_be_missing_or_null() -> None:
    missing = _parse({"files": []})
    nulled = _parse({"files": [], "usedBytes": None, "totalBytes": None})

    assert missing.used_bytes is None
    assert missing.total_bytes is None
    assert missing.model_fields_set == {"files"}
    assert nulled.used_bytes is None
    assert nulled.model_fields_set == {"files", "used_bytes", "total_bytes"}


@pytest.mark.parametrize(
    "answer",
    [{}, {"usedBytes": 1}, {"files": None}, {"files": {}}, {"files": "x"}, []],
)
def test_an_answer_without_a_list_of_files_is_refused(answer: object) -> None:
    with pytest.raises(ValidationError):
        _parse(answer)


def test_a_file_without_keys_or_with_nulls_is_read() -> None:
    result = _parse({"files": [{}, {"name": None, "size": None}]})

    assert result.files[0].model_fields_set == set()
    assert result.files[0].name is None
    assert result.files[1].model_fields_set == {"name", "size"}
    assert result.files[1].size is None


def test_unknown_keys_are_kept() -> None:
    result = _parse(
        {"files": [{"name": "a.gif", "size": 1, "added": 5}], "free": 3, "dirs": []}
    )

    assert result.model_extra == {"free": 3, "dirs": []}
    assert result.files[0].model_extra == {"added": 5}
    assert sorted(unknown_fields(result)) == ["added", "dirs", "free"]
