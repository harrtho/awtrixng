"""Tests for the models of the API keys."""

import json
import pickle
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

import awtrixng
from awtrixng import ResponseModel, SecretKeyStatus, SecretStatus
from tests.unknown_fields import unknown_fields

# A text that is no real value, and that no other value of a test holds.
_MARK = "SECRETMARK-7391-qd"


def _key(**changes: Any) -> dict[str, Any]:
    return {
        "key": "api_key",
        "label": "API key",
        "help": "where to find it",
        "set": False,
        "hosts": ["api.example.invalid"],
        **changes,
    }


def _status(**changes: Any) -> dict[str, Any]:
    return {"keys": [_key()], **changes}


def _parse_key(answer: object) -> SecretKeyStatus:
    return SecretKeyStatus.model_validate_json(json.dumps(answer))


def _parse(answer: object) -> SecretStatus:
    return SecretStatus.model_validate_json(json.dumps(answer))


def test_the_models_are_response_models_and_are_exported() -> None:
    for model in (SecretKeyStatus, SecretStatus):
        assert issubclass(model, ResponseModel)
        assert model.__name__ in awtrixng.__all__


def test_the_fields_have_their_wire_names() -> None:
    names = {name: field.alias for name, field in SecretKeyStatus.model_fields.items()}

    assert names == {
        "key": "key",
        "label": "label",
        "help": "help",
        "is_set": "set",
        "hosts": "hosts",
    }
    assert {name: field.alias for name, field in SecretStatus.model_fields.items()} == {
        "keys": "keys",
        "invalid": "invalid",
    }


def test_a_key_is_read_as_it_is() -> None:
    key = _parse_key(_key(set=True, hosts=["a.example.invalid", "b.example.invalid"]))

    assert key.key == "api_key"
    assert key.label == "API key"
    assert key.help == "where to find it"
    assert key.is_set is True
    assert key.hosts == ["a.example.invalid", "b.example.invalid"]
    assert unknown_fields(key) == []


def test_set_is_read_by_its_wire_name_and_by_the_name_of_the_field() -> None:
    by_wire_name = _parse_key(_key(set=True))
    by_name = SecretKeyStatus(
        key="api_key", label="", help="", is_set=True, hosts=["a.example.invalid"]
    )

    assert by_wire_name.is_set is True
    assert by_name.is_set is True
    assert by_wire_name.model_dump(by_alias=True)["set"] is True
    assert "is_set" not in by_wire_name.model_dump(by_alias=True)


def test_an_empty_label_and_help_are_read_as_empty_texts() -> None:
    key = _parse_key(_key(label="", help=""))

    assert key.label == ""
    assert key.help == ""


@pytest.mark.parametrize("name", ["key", "label", "help", "set", "hosts"])
def test_a_missing_key_of_a_key_is_an_error(name: str) -> None:
    answer = _key()
    del answer[name]

    with pytest.raises(ValidationError):
        _parse_key(answer)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("key", 1),
        ("key", None),
        ("label", 2),
        ("label", None),
        ("help", ["x"]),
        ("help", None),
        ("set", 1),
        ("set", "true"),
        ("set", None),
        ("hosts", "a.example.invalid"),
        ("hosts", None),
        ("hosts", [1]),
        ("hosts", {"a": "b"}),
    ],
)
def test_a_value_of_another_type_is_an_error(name: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _parse_key(_key(**{name: value}))


def test_a_status_holds_the_keys_in_the_order_of_the_answer() -> None:
    status = _parse(_status(keys=[_key(key="zeta"), _key(key="alpha", set=True)]))

    assert [key.key for key in status.keys] == ["zeta", "alpha"]
    assert [key.is_set for key in status.keys] == [False, True]
    assert all(isinstance(key, SecretKeyStatus) for key in status.keys)
    assert status.invalid is None
    assert unknown_fields(status) == []


def test_invalid_is_optional_and_a_status_may_hold_only_it() -> None:
    status = _parse({"invalid": "@secret: bad key"})

    assert status.invalid == "@secret: bad key"
    assert status.keys == []
    assert "keys" not in status.model_fields_set


def test_keys_are_optional_when_invalid_is_there() -> None:
    assert _parse({"keys": [], "invalid": "@secret: bad key"}).keys == []
    assert _parse({"keys": []}).keys == []


@pytest.mark.parametrize("answer", [{}, {"other": 1}])
def test_an_answer_with_neither_keys_nor_invalid_is_an_error(
    answer: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _parse(answer)


@pytest.mark.parametrize(
    "answer",
    [
        {"keys": None},
        {"keys": {}},
        {"keys": ["x"]},
        {"keys": [{"key": "only"}]},
        {"invalid": 1},
        {"invalid": None, "keys": "x"},
        {"keys": [], "invalid": ["x"]},
    ],
)
def test_a_value_of_another_type_in_a_status_is_an_error(answer: object) -> None:
    with pytest.raises(ValidationError):
        _parse(answer)


def test_unknown_keys_are_kept_in_model_extra() -> None:
    key = _parse_key(_key(newField=1))
    status = _parse(_status(newField=[2]))

    assert key.model_extra == {"newField": 1}
    assert status.model_extra == {"newField": [2]}
    assert unknown_fields(key) == ["newField"]
    assert unknown_fields(status) == ["newField"]


@pytest.mark.parametrize(
    "name", ["value", "apiValue", "secretValue", "token", "clientSecret", "auth"]
)
def test_an_unknown_key_that_names_a_secret_or_a_value_is_masked(name: str) -> None:
    key = _parse_key(_key(**{name: _MARK}))
    status = _parse(_status(**{name: _MARK}))

    for model in (key, status):
        extra = model.model_extra
        assert extra is not None
        assert isinstance(extra[name], SecretStr)
        assert extra[name].get_secret_value() == _MARK
        assert _MARK not in repr(model)
        assert _MARK not in str(model)
        assert _MARK not in model.model_dump_json()


def test_an_unknown_key_that_names_neither_is_not_masked() -> None:
    key = _parse_key(_key(note=_MARK))

    assert key.model_extra == {"note": _MARK}


def test_a_known_key_is_not_taken_for_a_secret() -> None:
    key = _parse_key(_key(key=_MARK))

    assert key.key == _MARK
    assert key.model_extra == {}


@pytest.mark.parametrize("value", [_MARK, 7, [_MARK], {"k": _MARK}])
def test_the_errors_of_the_validation_show_no_value(value: object) -> None:
    for parse, answer in (
        (
            _parse_key,
            _key(key=value, label=value, help=value, set=value, hosts=value),
        ),
        (_parse, _status(keys=[_key(key=value, set=value)], invalid=value)),
        (_parse, {"other": value}),
    ):
        with pytest.raises(ValidationError) as caught:
            parse(answer)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert all(
            _MARK not in str(error.get("msg")) for error in caught.value.errors()
        )


def test_the_models_can_be_copied_and_pickled() -> None:
    status = _parse(_status(keys=[_key(set=True)]))

    assert pickle.loads(pickle.dumps(status)) == status
    assert status.model_copy() == status
