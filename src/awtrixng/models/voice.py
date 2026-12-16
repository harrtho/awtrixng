"""The voice assistant of the clock."""

from typing import Any

from pydantic import Field, StrictBool, StrictFloat, StrictStr, model_validator

from awtrixng.models.base import ResponseModel, _hide_unknown_secrets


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
