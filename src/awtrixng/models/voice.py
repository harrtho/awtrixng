"""The voice assistant of the clock."""

import re
from typing import Annotated, Any, Final, Literal, Self, TypeAlias

from pydantic import (
    Field,
    SecretStr,
    StrictBool,
    StrictFloat,
    StrictStr,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)
from pydantic.config import ExtraValues
from pydantic_core import InitErrorDetails

from awtrixng.models.base import (
    _NULLABLE,
    _SECRET_MASK,
    RequestModel,
    ResponseModel,
    SecretValue,
    _hide_unknown_secrets,
)

# The characters that the clock takes in an address, a token and a pipeline by
# the upstream description: printable ASCII from ! to ~, without the backslash.
_SAFE: Final = re.compile(r"[!-\[\]-~]*", re.ASCII)
# The assistant that answers: nobody, Home Assistant or an app by its name.
_ASSISTANT: Final = re.compile(r"off|ha|app:(?P<name>[A-Za-z0-9_-]{1,32})", re.ASCII)
# The names that the upstream source refuses for an app, compared exactly as
# written, so app:Active is not refused.
_RESERVED_APPS: Final = frozenset({"active", "next", "previous", "order"})
_DEVICE: Final = re.compile(r"[A-Za-z0-9]*", re.ASCII)
_URL_MAX: Final = 512
_PIPELINE_MAX: Final = 128
_DEVICE_MAX: Final = 64
_TOKEN_MAX: Final = 4096
_CUTOFF_MIN: Final = 0.3
_CUTOFF_MAX: Final = 0.99

WakeSensitivity = Literal["low", "normal", "high"]
# A number in the range of the clock, which is never NaN or infinite.
_Cutoff: TypeAlias = Annotated[
    float, Field(ge=_CUTOFF_MIN, le=_CUTOFF_MAX, allow_inf_nan=False)
]


class VoiceConfig(ResponseModel):
    """The settings of the voice assistant, as ``voice.state`` reads them.

    By the upstream description ``assistant`` is ``"off"``, ``"ha"`` for Home
    Assistant or ``"app:<name>"`` for an installed app, and ``enabled`` is
    ``True`` while it is ``"ha"``. ``wake_word`` tells whether saying the wake
    word starts the assistant, ``wake_sensitivity`` is ``"low"``, ``"normal"``
    or ``"high"``, and ``wake_cutoff`` is a number from 0.3 to 0.99 that
    replaces the sensitivity while it is set, and ``None`` when it is not.
    ``url``, ``pipeline`` and ``device`` are the address of Home Assistant, the
    identifier of the chosen pipeline and the identifier of the device whose
    room the clock is in, each ``""`` when none is set. ``token_set`` says that
    an access token is stored: the clock never returns the token itself.
    ``assistant`` and ``wake_sensitivity`` are plain texts, so that a new value
    of a newer firmware does not break the parsing.

    All nine fields are required, and the types are strict: a missing one, or
    one of another type, fails the whole answer. ``wake_cutoff`` is read from a
    whole number as a float, and a ``bool`` is refused. ``assistant``, ``url``,
    ``pipeline`` and ``device`` are left out of ``repr`` and ``str``, as they
    identify a home and its services, and the messages of errors show no value.
    ``model_dump``, ``model_dump_json``, ``==`` and the attributes do use them.
    A key that is not known and names a secret is kept in ``model_extra`` with
    a mask instead of its value, as in ``SystemConfig``.

    This is the upstream description. It was not seen on a TC002.
    """

    enabled: StrictBool
    wake_word: StrictBool
    wake_sensitivity: StrictStr
    wake_cutoff: StrictFloat | None
    assistant: StrictStr = Field(repr=False)
    url: StrictStr = Field(repr=False)
    pipeline: StrictStr = Field(repr=False)
    device: StrictStr = Field(repr=False)
    token_set: StrictBool

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)


class VoiceState(ResponseModel):
    """The state of the voice assistant, as ``voice.state`` reads it.

    ``config`` holds the settings. ``state`` is a plain text: with Home
    Assistant ``"offline"``, ``"connecting"``, ``"ready"``, ``"starting"``,
    ``"listening"``, ``"processing"``, ``"speaking"`` or ``"error"``, with an
    app ``"ready"`` or ``"error"``, and ``"offline"`` with ``"off"``, by the
    upstream description. ``error`` is the code of what stops the assistant now
    and ``last_error`` the code of why the last request failed, each ``""``
    when there is none. The lists of codes are open, so both are plain texts.
    ``wake_word_available`` tells that the clock can hear the wake word, and
    ``wake_listening`` that it listens for it right now. ``assistant_apps``
    lists the names of the installed apps that can be the assistant, and
    ``pipelines`` the voice assistants of Home Assistant as the clock reports
    them, empty before it is connected. Each entry is an object that is kept
    as it was sent.

    All eight fields are required and the types are strict, so a missing one,
    or one of another type, fails the whole answer. ``assistant_apps`` and
    ``pipelines`` name things of a home and are left out of ``repr`` and
    ``str``, and the messages of errors show no value. A key that is not known
    and names a secret is kept in ``model_extra`` with a mask instead of its
    value.

    This is the upstream description. It was not seen on a TC002.
    """

    config: VoiceConfig
    state: StrictStr
    error: StrictStr
    last_error: StrictStr
    wake_word_available: StrictBool
    wake_listening: StrictBool
    assistant_apps: list[StrictStr] = Field(repr=False)
    pipelines: list[dict[str, Any]] = Field(repr=False)

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)


def _check_safe(value: str, name: str) -> str:
    if _SAFE.fullmatch(value) is None:
        raise ValueError(
            f"{name} must hold only printable ASCII characters without a backslash"
        )
    return value


def _check_length(value: str, name: str, limit: int) -> str:
    if len(value) > limit:
        raise ValueError(f"{name} must have at most {limit} characters")
    return value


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


class VoiceUpdate(RequestModel):
    """Changes of the voice assistant, for ``voice.update``.

    A field that is left out is not sent, so the clock keeps that value, and an
    update has to set at least one field. No field can be ``None`` except
    ``wake_cutoff``, whose ``None`` is sent as ``null`` and removes the cutoff,
    so that ``wake_sensitivity`` counts again. Unknown fields are errors, and
    the types are strict.

    ``assistant`` is ``"off"``, ``"ha"`` or ``"app:<name>"`` with a name of 1 to
    32 ASCII letters, digits, ``_`` or ``-`` that is not ``active``, ``next``,
    ``previous`` or ``order``. ``enabled`` sets ``assistant`` to ``"ha"`` for
    ``True`` and to ``"off"`` for ``False``, and when both are set,
    ``assistant`` counts, both by the upstream description. ``wake_cutoff`` is a
    number from 0.3 to 0.99, and NaN and infinity are refused. ``url`` has at most
    512 characters, ``pipeline`` at most 128 and ``device`` at most 64 ASCII
    letters and digits; each can be empty. ``url``, ``pipeline`` and ``token`` hold
    printable ASCII characters from ``!`` to ``~`` without a backslash.
    ``url`` is judged by the clock, which wants an address only, without a path
    and without a user name; the library checks the length and the characters.

    ``token`` is a secret, a ``str`` or a ``SecretStr``, held as ``SecretStr``:
    ``repr``, ``str``, ``model_dump`` and ``model_dump_json`` show a mask, and
    only the request holds the text. It has 1 to 4096 characters. An empty one
    is refused, as by the upstream description the clock takes it as a command to
    delete the stored token; ``clear_token=True`` is the way to do that, and it
    cannot be sent with a ``token``. The text of the mask is refused as well. By
    the upstream description a new ``url`` that differs in host, port or scheme
    from the stored one needs the ``token`` again in the same update.

    A ``ValidationError`` of this model shows no value anywhere: the messages
    name fields and limits, and ``errors()`` and ``json()`` hold a mask as the
    ``input`` of every error, as the input can be a dict that holds the token,
    also with a field that is misspelled. This holds for the constructor,
    assignments, ``model_copy(update=...)``, ``model_validate``, and for
    ``model_validate_json`` and ``model_validate_strings`` also when the text
    is not valid JSON or not valid UTF-8. Only the ``loc`` and the ``type``
    tell what was wrong. An error from ``model_construct`` or from code that
    calls the validator of pydantic directly is not covered.
    """

    assistant: str | None = None
    enabled: bool | None = None
    wake_word: bool | None = None
    wake_sensitivity: WakeSensitivity | None = None
    wake_cutoff: Annotated[_Cutoff | None, _NULLABLE] = None
    url: str | None = None
    pipeline: str | None = None
    device: str | None = None
    token: SecretValue | None = None
    clear_token: bool | None = None

    @field_validator("assistant", mode="after")
    @classmethod
    def _check_assistant(cls, value: str | None) -> str | None:
        if value is None:
            return None
        match = _ASSISTANT.fullmatch(value)
        if match is None:
            raise ValueError(
                "assistant must be off, ha or app: and a name of 1 to 32 ASCII "
                "letters, digits, _ or -"
            )
        if match["name"] in _RESERVED_APPS:
            raise ValueError("assistant must not name active, next, previous or order")
        return value

    @field_validator("url", mode="after")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _check_length(_check_safe(value, "url"), "url", _URL_MAX)

    @field_validator("pipeline", mode="after")
    @classmethod
    def _check_pipeline(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _check_length(_check_safe(value, "pipeline"), "pipeline", _PIPELINE_MAX)

    @field_validator("device", mode="after")
    @classmethod
    def _check_device(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if _DEVICE.fullmatch(value) is None:
            raise ValueError("device must hold only ASCII letters and digits")
        return _check_length(value, "device", _DEVICE_MAX)

    @field_validator("token", mode="after")
    @classmethod
    def _check_token(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        text = value.get_secret_value()
        if not text:
            raise ValueError(
                "token must not be empty: the clock takes an empty token as a "
                "command to delete it, use clear_token=True for that"
            )
        _check_safe(text, "token")
        _check_length(text, "token", _TOKEN_MAX)
        return value

    @field_validator("clear_token", mode="after")
    @classmethod
    def _check_clear_token(cls, value: bool | None) -> bool | None:
        if value is False:
            raise ValueError("clear_token must be True, leave it unset otherwise")
        return value

    @model_validator(mode="after")
    def _token_or_clear(self) -> Self:
        if self.token is not None and self.clear_token is not None:
            raise ValueError("token and clear_token cannot be set together")
        return self

    # Declared last, so that it wraps the validators above, the check of the
    # model among them.
    @model_validator(mode="wrap")
    @classmethod
    def _hide_the_input_of_errors(
        cls, data: Any, handler: ValidatorFunctionWrapHandler
    ) -> Any:
        try:
            return handler(data)
        except ValidationError as error:
            hidden = _without_inputs(error)
        # Raised outside of the handler, so that the error that holds the
        # inputs is neither the cause nor the context.
        raise hidden

    # Text that is not valid JSON fails before the validator above runs, and
    # its error holds the whole text, so these two hide the inputs as well.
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
