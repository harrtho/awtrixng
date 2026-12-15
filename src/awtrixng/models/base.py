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
    field_validator,
)
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticSerializationError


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
