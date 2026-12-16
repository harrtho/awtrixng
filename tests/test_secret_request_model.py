"""Tests for ``SecretRequestModel``, the base of request models with secrets."""

import importlib
import pkgutil
from typing import Any, Self, get_args, get_origin

import pytest
from pydantic import (
    Secret,
    SecretBytes,
    SecretStr,
    ValidationError,
    ValidatorFunctionWrapHandler,
    model_validator,
)

import awtrixng
from awtrixng import RequestModel, SystemUpdate, VoiceUpdate
from awtrixng.models.base import SecretRequestModel, SecretValue, _hide_the_inputs
from tests.test_voice_model import _shown_by

_MARK = "BASEMARK-2048-kd"


class _Plain(SecretRequestModel):
    key: SecretValue | None = None
    name: str | None = None


class _Checked(SecretRequestModel):
    key: SecretValue | None = None
    name: str | None = None

    @model_validator(mode="after")
    def _not_both(self) -> Self:
        if self.key is not None and self.name is not None:
            raise ValueError("key and name cannot be set together")
        return self

    # The documented way for a model validator that runs after the validation.
    @model_validator(mode="wrap")
    @classmethod
    def _hide_the_input_of_the_check(
        cls, data: Any, handler: ValidatorFunctionWrapHandler
    ) -> Any:
        return _hide_the_inputs(data, handler)


def _subclasses(base: type[RequestModel]) -> list[type[RequestModel]]:
    found: list[type[RequestModel]] = []
    for subclass in base.__subclasses__():
        found += [subclass, *_subclasses(subclass)]
    return found


def _holds_a_secret(annotation: object) -> bool:
    """Tell whether a type is, or contains, SecretStr, SecretBytes or Secret[...]."""
    origin = get_origin(annotation) or annotation
    if isinstance(origin, type) and issubclass(
        origin, (SecretStr, SecretBytes, Secret)
    ):
        return True
    return any(_holds_a_secret(argument) for argument in get_args(annotation))


class _Bytes(RequestModel):
    key: SecretBytes | None = None


class _Generic(RequestModel):
    keys: list[Secret[int]] | None = None


class _Nothing(RequestModel):
    keys: list[str | int] | None = None


@pytest.mark.parametrize(
    ("model", "expected"),
    [(_Plain, True), (_Bytes, True), (_Generic, True), (_Nothing, False)],
)
def test_a_secret_is_found_in_any_form_of_the_annotation(
    model: type[RequestModel], expected: bool
) -> None:
    found = any(
        _holds_a_secret(field.annotation) for field in model.model_fields.values()
    )

    assert found is expected


def test_every_request_model_with_a_secret_is_a_secret_request_model() -> None:
    for module in pkgutil.walk_packages(awtrixng.__path__, "awtrixng."):
        importlib.import_module(module.name)
    holders = {
        model
        for model in _subclasses(RequestModel)
        if model.__module__.startswith("awtrixng.")
        and any(
            _holds_a_secret(field.annotation) for field in model.model_fields.values()
        )
    }

    assert holders == {SystemUpdate, VoiceUpdate}
    assert all(issubclass(model, SecretRequestModel) for model in holders)


def test_a_check_after_the_validation_without_a_wrap_validator_is_refused() -> None:
    with pytest.raises(TypeError, match="mode='wrap'"):

        class _Unwrapped(SecretRequestModel):
            key: SecretValue | None = None

            @model_validator(mode="after")
            def _check(self) -> Self:
                return self


def test_a_wrap_validator_before_the_check_is_not_enough() -> None:
    with pytest.raises(TypeError, match="mode='wrap'"):

        class _WrongOrder(SecretRequestModel):
            key: SecretValue | None = None

            @model_validator(mode="wrap")
            @classmethod
            def _hide(cls, data: Any, handler: ValidatorFunctionWrapHandler) -> Any:
                return _hide_the_inputs(data, handler)

            @model_validator(mode="after")
            def _check(self) -> Self:
                return self


@pytest.mark.parametrize("model", [_Plain, _Checked])
@pytest.mark.parametrize(
    "fields",
    [
        {"key": _MARK.encode()},
        {"key": _MARK, "nope": _MARK},
        {"keys": _MARK},
        {"key": _MARK, "name": 5},
    ],
)
def test_the_errors_of_a_subclass_hold_a_mask(
    model: type[SecretRequestModel], fields: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError) as constructed:
        model(**fields)
    with pytest.raises(ValidationError) as validated:
        model.model_validate(fields)

    for error in (constructed.value, validated.value):
        assert {line["input"] for line in error.errors()} == {"**********"}
        assert not any(_MARK in text for text in _shown_by(error))


def test_the_check_of_a_model_that_runs_after_the_validation_is_covered() -> None:
    with pytest.raises(ValidationError) as caught:
        _Checked(key=_MARK, name="a")

    assert [line["loc"] for line in caught.value.errors()] == [()]
    assert {line["input"] for line in caught.value.errors()} == {"**********"}
    assert not any(_MARK in text for text in _shown_by(caught.value))


def test_the_plain_errors_of_the_base_class_stay_a_validation_error() -> None:
    with pytest.raises(ValidationError) as caught:
        _Plain.model_validate_json("{")

    assert type(caught.value) is ValidationError
    assert caught.value.title == "_Plain"
