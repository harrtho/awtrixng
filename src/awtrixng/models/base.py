"""Base classes and helpers shared by all models."""

from collections.abc import Mapping, Sequence
from contextlib import suppress
from enum import Enum
from typing import Annotated, Any, Final, Self, TypeAlias

from pydantic import (
    BaseModel,
    ConfigDict,
    PlainSerializer,
    PlainValidator,
    Secret,
    SecretStr,
    SerializationInfo,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel
from pydantic.config import ExtraValues
from pydantic_core import InitErrorDetails, PydanticSerializationError


class _NullableMarker:
    """Type of ``_NULLABLE``."""


# Marks a request field that can be set to None, which is sent as null:
# ``color: Annotated[str | None, _NULLABLE] = None``
_NULLABLE: Final = _NullableMarker()


class Unset(Enum):
    """Type of ``UNSET``."""

    UNSET = "UNSET"

    def __repr__(self) -> str:
        return "UNSET"


# Default of a method argument for which None has a meaning of its own.
UNSET: Final = Unset.UNSET

# Serialization context key under which secrets are written as plain text.
_REVEAL_SECRETS: Final = "reveal_secrets"
# What a SecretStr that is not empty shows instead of its text.
_SECRET_MASK: Final = "**********"


# A key that is not known to a response model and holds one of these words is
# taken for a secret, so that a key of a newer firmware does not show its value.
_SECRET_WORDS: Final = (
    "pass",
    "key",
    "secret",
    "token",
    "pwd",
    "psk",
    "cred",
    "auth",
    "bearer",
)


def _hide(value: object) -> object:
    """Wrap a value so that ``repr`` and the dumps show a mask and no content."""
    if value is None or isinstance(value, SecretStr | Secret):
        return value
    return SecretStr(value) if isinstance(value, str) else Secret(value)


def _hide_unknown_secrets(model: type[BaseModel], data: Any) -> Any:
    """Hide the value of every unknown key of ``data`` that names a secret.

    This is the body of a ``mode="before"`` validator of a response model.
    Anything but a dict is returned as it is.
    """
    if not isinstance(data, dict):
        return data
    known = set(model.model_fields)
    known.update(field.alias for field in model.model_fields.values() if field.alias)
    return {
        key: (
            _hide(value)
            if key not in known
            and isinstance(key, str)
            and any(word in key.casefold() for word in _SECRET_WORDS)
            else value
        )
        for key, value in data.items()
    }


def _as_secret(value: object) -> SecretStr:
    if isinstance(value, SecretStr):
        return value
    if isinstance(value, str):
        return SecretStr(value)
    raise ValueError("expected a str or SecretStr")


def _parse_secret(value: object) -> SecretStr:
    secret = _as_secret(value)
    # A dumped model holds the mask, which must not become the secret.
    if secret.get_secret_value() == _SECRET_MASK:
        raise ValueError("this is the mask of a secret, not the secret")
    return secret


def _dump_secret(value: object, info: SerializationInfo) -> SecretStr | str:
    # A list or dict that was changed in place can hold a plain str.
    secret = _parse_secret(value)
    if not info.mode_is_json():
        return secret
    if info.context and info.context.get(_REVEAL_SECRETS):
        return secret.get_secret_value()
    return str(secret)


# A request field for a password, token or key. It holds a SecretStr, which is
# masked in repr and dumps and revealed only when the request is built. A str
# that is put into a list or dict in place stays a str, so repr shows it. The
# text of the mask itself is rejected.
SecretValue: TypeAlias = Annotated[
    str | SecretStr,
    PlainValidator(_parse_secret),
    PlainSerializer(_dump_secret),
]


class RequestModel(BaseModel):
    """Base class of the data that is sent to the clock.

    Values are not converted from other types and unknown fields are errors.
    The constructor, assignments and ``model_copy(update=...)`` validate their
    values, while ``model_construct()`` checks nothing. A list or dict that is
    changed in place is not validated at once either. Building the request
    validates all fields that are set again, also those of nested models.

    A field that is not set is not sent. Only some fields can be set to
    ``None``, which is then sent as ``null``. For this reason a dump can only be
    validated again if it was made with ``exclude_unset=True``.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        validate_assignment=True,
        alias_generator=to_camel,
        validate_by_name=True,
        hide_input_in_errors=True,
    )

    # Defaults are not validated, so this sees only values that were given.
    @field_validator("*")
    @classmethod
    def _reject_none(cls, value: object, info: ValidationInfo) -> object:
        if value is None:
            assert info.field_name is not None
            if _NULLABLE not in cls.model_fields[info.field_name].metadata:
                raise ValueError("None is not allowed, leave the field unset")
        return value

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        """Return a copy, with the fields in ``update`` set to new values.

        Unlike in pydantic, the new values are validated. The keys are field
        names.
        """
        copied = super().model_copy(deep=deep)
        if update is None:
            return copied
        values = {name: getattr(copied, name) for name in copied.model_fields_set}
        return type(self).model_validate(
            {**values, **update}, by_alias=False, by_name=True
        )


def _without_inputs(error: ValidationError) -> ValidationError:
    """Return ``error`` with a mask in place of every input that it carries."""
    lines = [
        InitErrorDetails(
            type=line["type"],
            loc=line["loc"],
            input=_SECRET_MASK,
            ctx=line.get("ctx", {}),
        )
        for line in error.errors(include_url=False)
    ]
    return ValidationError.from_exception_data(error.title, lines, hide_input=True)


def _hide_the_inputs(data: Any, handler: ValidatorFunctionWrapHandler) -> Any:
    """Validate ``data`` with ``handler``, and hide the inputs of its errors.

    This is the body of the ``mode="wrap"`` validator of a model that holds
    secrets.
    """
    try:
        return handler(data)
    except ValidationError as error:
        hidden = _without_inputs(error)
    # Raised outside of the handler, so that the error that holds the inputs is
    # neither the cause nor the context.
    raise hidden


class SecretRequestModel(RequestModel):
    """Base class of the request models that hold a secret.

    pydantic puts the input of every error into ``errors()`` and ``json()``,
    and the input of a model is the whole dict, so a secret would be in the
    error of any other field, of a field that is misspelled and of a secret of
    the wrong type. A ``ValidationError`` of this model holds a mask as the
    ``input`` of every error instead, so that only the ``loc`` and the ``type``
    tell what was wrong, and it has no cause and no context. This holds for the
    constructor, assignments, ``model_copy(update=...)``, ``model_validate``,
    and ``model_validate_json`` and ``model_validate_strings``, also for text
    that is not valid JSON or not valid UTF-8, which fails before any validator
    runs.

    Not covered:

    - ``pydantic.TypeAdapter(Model).validate_json`` of malformed JSON text, and
      a parent model that embeds the model and validates malformed JSON text.
      The failure happens before any validator runs, so the error is the plain
      one of pydantic. Only ``model_validate_json`` and
      ``model_validate_strings`` of the class itself are covered.
    - ``model_construct`` validates nothing. A ``str`` that is given for a
      secret stays a plain ``str``, so ``repr`` and ``str`` show it, while
      ``model_dump`` and ``model_dump_json`` still show a mask.

    The ``input`` of every line of an error is the mask, and the ``ctx`` is
    ``{}`` where a line had none.

    A model validator of a subclass with ``mode="after"`` is outside of the
    validator below, and a name that is declared again keeps its place. A
    subclass that has such a validator declares a ``mode="wrap"`` validator of
    its own after it, under another name, that calls ``_hide_the_inputs``.
    Without it, the check of the subclass would raise an error that holds the
    whole input, and nothing would show that. A subclass that does not do this
    fails at its definition with a ``TypeError``.
    """

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        modes = [
            decorator.info.mode
            for decorator in cls.__pydantic_decorators__.model_validators.values()
        ]
        after = [index for index, mode in enumerate(modes) if mode == "after"]
        wrapped = [index for index, mode in enumerate(modes) if mode == "wrap"]
        if after and not (wrapped and wrapped[-1] > after[-1]):
            raise TypeError(
                f"{cls.__name__} has a model validator with mode='after' and no "
                "model validator with mode='wrap' declared after it, so its "
                "errors would hold the inputs; see SecretRequestModel"
            )

    # Declared in the base class, so that it wraps the validators of the fields.
    @model_validator(mode="wrap")
    @classmethod
    def _hide_the_input_of_errors(
        cls, data: Any, handler: ValidatorFunctionWrapHandler
    ) -> Any:
        return _hide_the_inputs(data, handler)

    @classmethod
    def model_validate_json(
        cls,
        json_data: str | bytes | bytearray,
        *,
        strict: bool | None = None,
        extra: ExtraValues | None = None,
        context: Any | None = None,
        by_alias: bool | None = None,
        by_name: bool | None = None,
    ) -> Self:
        """Validate JSON text. An error holds a mask as the input of each line."""
        try:
            return super().model_validate_json(
                json_data,
                strict=strict,
                extra=extra,
                context=context,
                by_alias=by_alias,
                by_name=by_name,
            )
        except ValidationError as error:
            hidden = _without_inputs(error)
        raise hidden

    @classmethod
    def model_validate_strings(
        cls,
        obj: Any,
        *,
        strict: bool | None = None,
        extra: ExtraValues | None = None,
        context: Any | None = None,
        by_alias: bool | None = None,
        by_name: bool | None = None,
    ) -> Self:
        """Validate strings. An error holds a mask as the input of each line."""
        try:
            return super().model_validate_strings(
                obj,
                strict=strict,
                extra=extra,
                context=context,
                by_alias=by_alias,
                by_name=by_name,
            )
        except ValidationError as error:
            hidden = _without_inputs(error)
        raise hidden


class ResponseModel(BaseModel):
    """Base class of the data that is read from the clock.

    Unknown fields are kept in ``model_extra``, so that newer firmware does not
    break parsing.
    """

    model_config = ConfigDict(
        extra="allow",
        alias_generator=to_camel,
        validate_by_name=True,
        # Answers can hold passwords and keys.
        hide_input_in_errors=True,
    )


def _revalidate(value: object) -> None:
    """Validate every request model that is, or is held by, ``value`` again."""
    if isinstance(value, RequestModel):
        # This validates the set fields, but trusts model instances in them.
        value.model_copy(update={})
        for name in value.model_fields_set:
            _revalidate(getattr(value, name))
    elif isinstance(value, Mapping):
        for item in value.values():
            _revalidate(item)
    elif isinstance(value, Sequence) and not isinstance(value, str | bytes):
        for item in value:
            _revalidate(item)


def _wire_dump(model: RequestModel, *, reveal_secrets: bool = False) -> dict[str, Any]:
    """Return the JSON object that is sent for a request model.

    Secrets are masked unless ``reveal_secrets`` is true, which is only meant
    for the body of a request. The model and the models in it are validated
    again. A model that holds an invalid value raises ``ValueError``.
    """
    # A list or dict that contains itself ends in a RecursionError.
    with suppress(ValidationError, PydanticSerializationError, RecursionError):
        _revalidate(model)
        return model.model_dump(
            mode="json",
            by_alias=True,
            exclude_unset=True,
            context={_REVEAL_SECRETS: reveal_secrets},
            warnings="error",
        )
    # A suppressed error can show values, also secret ones. Raising here keeps
    # it out of the context of the new error.
    raise ValueError(
        f"{type(model).__name__} holds an invalid value, "
        "perhaps in a list or dict that was changed in place"
    )
