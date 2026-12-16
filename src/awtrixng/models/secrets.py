"""The API keys that the scripts declare."""

from typing import Any

from pydantic import Field, StrictBool, StrictStr, model_validator

from awtrixng.models.base import ResponseModel, _hide, _hide_unknown_secrets

# The words of base._SECRET_WORDS do not hold this one, which an unknown key of
# these models can carry as the value of a key.
_VALUE_WORD = "value"


def _mask_unknown(model: type[ResponseModel], data: Any) -> Any:
    """Hide the value of every unknown key that names a secret or a value."""
    data = _hide_unknown_secrets(model, data)
    if not isinstance(data, dict):
        return data
    known = set(model.model_fields)
    known.update(field.alias for field in model.model_fields.values() if field.alias)
    return {
        key: (
            _hide(value)
            if key not in known
            and isinstance(key, str)
            and _VALUE_WORD in key.casefold()
            else value
        )
        for key, value in data.items()
    }


class SecretKeyStatus(ResponseModel):
    """One API key that a script declares, as the clock describes it.

    ``key`` is the name of the key, as the ``@secret`` line of the script gives
    it. ``label`` and ``help`` are the texts of that line, ``""`` while the line
    gives none. ``is_set`` says that a value is saved, and is sent as ``set``:
    the clock never returns the value of a key. ``hosts`` lists the hosts that
    the script may send the key to. awtrix-linux listed the hosts of a line
    ``b, a, a`` as ``a, b``, sorted and without the repeated one, and did not
    check the form of a host. Nothing was seen on a TC002.

    All five fields are required and the types are strict, so a missing one, or
    one of another type, fails the whole answer. The messages of errors show no
    value. A key that is not known and names a secret or a value is kept in
    ``model_extra`` with a mask instead of its value.

    Seen on awtrix-linux with these keys. A TC002 was not asked.
    """

    key: StrictStr
    label: StrictStr
    help: StrictStr
    is_set: StrictBool = Field(alias="set")
    hosts: list[StrictStr]

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _mask_unknown(cls, data)


class SecretStatus(ResponseModel):
    """The API keys of one script, as the clock describes them.

    ``keys`` lists the keys that the ``@secret`` lines of the script declare, in
    the order of the lines, and is empty if the answer has none. ``invalid``
    tells why the lines cannot be used and is ``None`` otherwise: the answer is
    then 200 with ``invalid`` and without ``keys``, and nothing can be saved for
    the script until the line is corrected.

    At least one of the two keys must be in the answer, otherwise the whole
    answer fails. The types are strict, and the messages of errors show no
    value. A key that is not known and names a secret or a value is kept in
    ``model_extra`` with a mask instead of its value.

    Seen on awtrix-linux with these keys. A TC002 was not asked.
    """

    keys: list[SecretKeyStatus] = Field(default_factory=list)
    invalid: StrictStr | None = None

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _mask_unknown(cls, data)

    @model_validator(mode="after")
    def _need_keys_or_invalid(self) -> "SecretStatus":
        if not {"keys", "invalid"} & self.model_fields_set:
            raise ValueError("expected keys or invalid")
        return self
