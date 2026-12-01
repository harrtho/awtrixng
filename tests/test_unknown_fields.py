"""Tests that unknown fields of answers are found."""

import pytest

from awtrixng.models.capabilities import Capabilities
from awtrixng.models.state import IndicatorState
from tests.answers import ESP32_CAPABILITIES
from tests.unknown_fields import unknown_fields

_INDICATOR = IndicatorState.model_validate({"on": True, "madeUp": 1})


def test_known_answer_has_no_unknown_fields() -> None:
    assert unknown_fields(Capabilities.model_validate(ESP32_CAPABILITIES)) == []


def test_unknown_fields_are_found_at_every_depth() -> None:
    answer = {
        **ESP32_CAPABILITIES,
        "newAtTheTop": True,
        # In a model that is a field.
        "display": {"newInAModel": 1},
        # In a model that is in a list.
        "fonts": [{}, {"newInAList": 2}],
    }

    assert unknown_fields(Capabilities.model_validate(answer)) == [
        "newAtTheTop",
        "newInAModel",
        "newInAList",
    ]


@pytest.mark.parametrize(
    "value",
    [[_INDICATOR], (_INDICATOR,), {"key": _INDICATOR}, {"key": [(_INDICATOR,)]}],
    ids=["list", "tuple", "mapping", "nested"],
)
def test_models_in_containers_are_searched(value: object) -> None:
    assert unknown_fields(value) == ["madeUp"]
