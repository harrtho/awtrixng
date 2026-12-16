"""Requests about the voice assistant of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser, parse_ok
from awtrixng.models.base import _wire_dump
from awtrixng.models.voice import VoiceState, VoiceUpdate

_PATH: Final = "/api/v1/voice"
# The route exists only where the capability flag voice is true, and no platform
# is named, as the flag tells whether the clock has it. By the upstream
# description the routes are those of the tc002, and awtrix-linux reports the flag
# only where it can listen and speak.
_STATE: Final = Requirement("the voice assistant state", flags=frozenset({"voice"}))
_START_PATH: Final = "/api/v1/voice/start"
_START: Final = Requirement("starting the voice assistant", flags=frozenset({"voice"}))
_UPDATE: Final = Requirement("changing the voice assistant", flags=frozenset({"voice"}))
# By the upstream description the route accepts only requests with this marker
# header and an Origin header that names the clock, as the web UI sends them.
_MARKER: Final = "X-Awtrix-Voice"
# By the upstream description the route reads at most 8192 bytes of the body. The
# limit is the same for every platform, so no platform is looked up to check it.
_UPDATE_BODY_LIMIT: Final = 8192


def get_voice() -> Operation[VoiceState]:
    """Read the state of the voice assistant of the clock.

    The request is a ``GET`` without a body, a query or a header of its own: by
    the upstream description it is the one route of the assistant that does not
    act like the web UI. The answer is read as a ``VoiceState``, whose errors
    show no value, as the settings name a home and its services. The clock must
    report the capability flag ``voice``, and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(VoiceState),
        requires=_STATE,
    )


def update_voice(update: VoiceUpdate) -> Operation[None]:
    """Change the settings of the voice assistant of the clock.

    The request is a ``POST`` with only the fields that ``update`` sets, as
    compact JSON in the wire names. The body is built here, so a later change of
    ``update`` is not seen, and the models in it are validated again. The token
    is written as text here and nowhere else: not in ``repr`` of the operation,
    and not in an error. ``None`` is sent as ``null`` for ``wake_cutoff`` only.
    ``ValueError`` is raised for an ``update`` that is no ``VoiceUpdate``, one
    that sets nothing, and one that holds an invalid value, such as an empty
    token that was put in without validation. The messages name fields and types
    and never values.

    By the upstream description the route acts like the web UI: the operation
    has the marker header ``X-Awtrix-Voice``, so a client sends the header with
    the value ``1`` and an ``Origin`` header only with ``allow_web_ui_routes=True``,
    and raises ``WebUiRoutesDisabledError`` without it. The body is limited to
    8192 bytes, for every platform, and ``PayloadTooLargeError`` is raised for a
    larger one before it is sent. The answer must be ``{"ok": true}``, and nothing
    is returned. The clock must report the capability flag ``voice``, and no
    platform is named. The cached capabilities are kept.
    """
    if not isinstance(update, VoiceUpdate):
        raise ValueError(  # noqa: TRY004
            f"update must be a VoiceUpdate, not {type(update).__name__}"
        )
    body = _wire_dump(update, reveal_secrets=True)
    if not body:
        raise ValueError("update sets nothing: set at least one field")
    return Operation(
        method="POST",
        path=_PATH,
        json_body=body,
        parse=parse_ok,
        requires=_UPDATE,
        body_limit=_UPDATE_BODY_LIMIT,
        web_ui_header=_MARKER,
    )


def start_voice() -> Operation[None]:
    """Start the voice assistant, as if the knob of the clock were held.

    The request is a ``POST`` without a body and without a query. By the
    upstream description it starts Home Assistant Voice, or opens the app that
    ``assistant`` names, and the clock answers ``{"ok": true}`` once that was
    done, so nothing is returned. The route acts like the web UI, so the
    operation has the marker header ``X-Awtrix-Voice`` and a client sends it with
    an ``Origin`` header only with ``allow_web_ui_routes=True``, and raises
    ``WebUiRoutesDisabledError`` without it. The clock must report the
    capability flag ``voice``, and no platform is named. By the upstream
    description 409 with the code ``voiceUnavailable`` says that nothing was
    started, such as while the assistant is off, not connected or busy, and 405
    that the method was not ``POST``.
    """
    return Operation(
        method="POST",
        path=_START_PATH,
        parse=parse_ok,
        requires=_START,
        web_ui_header=_MARKER,
    )
