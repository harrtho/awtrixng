"""Tests for the model of the activation answer."""

import json
import pickle
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Activation, ResponseModel
from tests.unknown_fields import unknown_fields

# A text that is no real value, and that no other value of a test holds.
_MARK = "ACTIVATIONMARK-3318-qz"


def _parse(answer: object) -> Activation:
    return Activation.model_validate_json(json.dumps(answer))


def test_the_model_is_a_response_model_and_is_exported() -> None:
    assert issubclass(Activation, ResponseModel)
    assert "Activation" in awtrixng.__all__


def test_the_field_has_its_wire_name() -> None:
    names = {name: field.alias for name, field in Activation.model_fields.items()}

    assert names == {"consent": "consent"}


@pytest.mark.parametrize("consent", [True, False, None])
def test_the_answer_is_read_as_it_is(consent: bool | None) -> None:
    activation = _parse({"consent": consent})

    assert activation.consent is consent
    assert unknown_fields(activation) == []


def test_an_unanswered_question_is_none_and_never_false() -> None:
    activation = _parse({"consent": None})

    assert activation.consent is None
    assert activation.consent is not False
    assert activation.model_fields_set == {"consent"}


@pytest.mark.parametrize("consent", [True, False, None])
def test_the_answer_is_read_completely(consent: bool | None) -> None:
    dumped = _parse({"consent": consent}).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )

    assert dumped == {"consent": consent}


@pytest.mark.parametrize("answer", [{}, {"other": True}])
def test_a_missing_key_is_an_error(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _parse(answer)


@pytest.mark.parametrize("consent", [1, 0, "true", "false", "", 1.0, [], {}, [True]])
def test_a_value_that_is_no_boolean_is_an_error(consent: object) -> None:
    with pytest.raises(ValidationError):
        _parse({"consent": consent})


def test_unknown_keys_are_kept_in_model_extra() -> None:
    activation = _parse({"consent": True, "newKey": 1})

    assert activation.model_extra == {"newKey": 1}
    assert unknown_fields(activation) == ["newKey"]


@pytest.mark.parametrize("value", [_MARK, 7, [_MARK]])
def test_the_errors_of_the_validation_show_no_value(value: object) -> None:
    with pytest.raises(ValidationError) as caught:
        _parse({"consent": value})

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert all(_MARK not in str(error.get("msg")) for error in caught.value.errors())


def test_the_model_can_be_copied_and_pickled() -> None:
    activation = _parse({"consent": False})

    assert pickle.loads(pickle.dumps(activation)) == activation
    assert activation.model_copy() == activation
