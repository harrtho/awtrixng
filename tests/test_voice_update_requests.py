"""Tests for the request that changes the settings of the voice assistant."""

import json
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import (
    ApiError,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    VoiceUpdate,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import Operation, read_answer
from awtrixng._requests.voice import update_voice
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-6613-wk"
_PATH = "/api/v1/voice"


def _config(*, allow: bool = True, host: str = "clock.invalid", **options: Any) -> Any:
    return client_config(
        host,
        port=options.get("port"),
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=allow,
    )


def _content(operation: Operation[None], **options: Any) -> bytes:
    content = request_arguments(_config(**options), operation)["content"]
    assert content is not None
    return content


def _body(update: VoiceUpdate) -> Any:
    return update_voice(update).json_body


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def test_the_update_is_a_post_with_the_marker_and_a_limit() -> None:
    operation = update_voice(VoiceUpdate(wake_word=True))

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-Voice"
    assert operation.body_limit == 8192
    assert operation.drops_capabilities is False
    assert operation.success == {200}
    assert operation.json_body is not UNSET


def test_the_update_needs_the_flag_voice_and_no_platform() -> None:
    requirement = update_voice(VoiceUpdate(wake_word=True)).requires

    assert requirement is not None
    assert requirement.feature == "changing the voice assistant"
    assert requirement.flags == {"voice"}
    assert requirement.platforms == frozenset()


@pytest.mark.parametrize(
    ("update", "body"),
    [
        (VoiceUpdate(wake_word=True), {"wakeWord": True}),
        (VoiceUpdate(wake_word=False), {"wakeWord": False}),
        (VoiceUpdate(assistant="app:abc"), {"assistant": "app:abc"}),
        (VoiceUpdate(enabled=True), {"enabled": True}),
        (
            VoiceUpdate(enabled=False, assistant="ha"),
            {"enabled": False, "assistant": "ha"},
        ),
        (VoiceUpdate(wake_sensitivity="low"), {"wakeSensitivity": "low"}),
        (VoiceUpdate(wake_cutoff=0.5), {"wakeCutoff": 0.5}),
        (VoiceUpdate(wake_cutoff=None), {"wakeCutoff": None}),
        (VoiceUpdate(url="http://home:8123"), {"url": "http://home:8123"}),
        (VoiceUpdate(url=""), {"url": ""}),
        (VoiceUpdate(pipeline=""), {"pipeline": ""}),
        (VoiceUpdate(device="abc123"), {"device": "abc123"}),
        (VoiceUpdate(clear_token=True), {"clearToken": True}),
        (VoiceUpdate(token="abc"), {"token": "abc"}),
        (VoiceUpdate(token=SecretStr("abc")), {"token": "abc"}),
        (
            VoiceUpdate(url="http://h", token="t", pipeline="p"),
            {"url": "http://h", "token": "t", "pipeline": "p"},
        ),
    ],
)
def test_the_body_holds_exactly_the_fields_that_are_set(
    update: VoiceUpdate, body: dict[str, Any]
) -> None:
    assert _body(update) == body


def test_the_body_is_compact_json_with_null_for_the_cutoff() -> None:
    operation = update_voice(VoiceUpdate(wake_cutoff=None, wake_word=True))

    assert _content(operation) == b'{"wakeWord":true,"wakeCutoff":null}'


def test_the_body_does_not_follow_a_later_change_of_the_update() -> None:
    update = VoiceUpdate(wake_word=True)
    operation = update_voice(update)

    update.url = "http://other"

    assert operation.json_body == {"wakeWord": True}


def test_the_headers_are_the_marker_and_the_origin_of_the_clock() -> None:
    arguments = request_arguments(
        _config(host="Clock.Invalid:8080"), update_voice(VoiceUpdate(wake_word=True))
    )

    assert arguments["headers"] == {
        "Content-Type": "application/json",
        "X-Awtrix-Voice": "1",
        "Origin": "http://clock.invalid:8080",
    }


def test_the_headers_of_a_client_for_an_ipv6_address_hold_the_brackets() -> None:
    arguments = request_arguments(
        _config(host="[::1]:8080"), update_voice(VoiceUpdate(wake_word=True))
    )

    assert arguments["headers"]["Origin"] == "http://[::1]:8080"


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(
            _config(allow=False), update_voice(VoiceUpdate(wake_word=True))
        )


def test_an_update_that_sets_nothing_is_refused() -> None:
    with pytest.raises(ValueError, match="sets nothing"):
        update_voice(VoiceUpdate())


@pytest.mark.parametrize("update", [None, {"wake_word": True}, "x", 1, VoiceUpdate])
def test_an_argument_that_is_no_update_is_refused_without_its_value(
    update: Any,
) -> None:
    with pytest.raises(ValueError, match="must be a VoiceUpdate") as caught:
        update_voice(update)

    assert type(caught.value) is ValueError


def test_an_update_that_was_built_without_validation_is_checked_again() -> None:
    update = VoiceUpdate.model_construct(token=f"{_MARK}-a b")
    update.__pydantic_fields_set__.add("token")

    with pytest.raises(ValueError, match="invalid value") as caught:
        update_voice(update)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("token", ["", f"{_MARK} a"])
def test_a_bad_token_that_was_put_in_without_validation_never_reaches_the_body(
    token: str,
) -> None:
    update = VoiceUpdate.model_construct(token=SecretStr(token))
    update.__pydantic_fields_set__.add("token")

    with pytest.raises(ValueError, match="invalid value") as caught:
        update_voice(update)

    assert _MARK not in str(caught.value)


def test_an_update_after_a_failed_assignment_is_refused_without_the_token() -> None:
    update = VoiceUpdate(token=f"{_MARK}-a", wake_word=True)
    with pytest.raises(ValidationError):
        update.clear_token = True

    with pytest.raises(ValueError, match="invalid value") as caught:
        update_voice(update)

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_token_with_the_clear_flag_that_was_put_in_is_refused() -> None:
    update = VoiceUpdate.model_construct(token=SecretStr("abc"), clear_token=True)
    update.__pydantic_fields_set__.update({"token", "clear_token"})

    with pytest.raises(ValueError, match="invalid value"):
        update_voice(update)


def test_the_token_is_in_the_body_and_nowhere_else() -> None:
    update = VoiceUpdate(token=f"{_MARK}-a", wake_word=True)
    operation = update_voice(update)
    arguments = request_arguments(_config(), operation)

    assert _MARK.encode() in _content(operation)
    shown = [
        repr(operation),
        str(operation),
        repr(update),
        str(update),
        repr(arguments["headers"]),
        repr(arguments["params"]),
        str(update.model_dump()),
        update.model_dump_json(),
        repr(update.token),
    ]
    assert not any(_MARK in text for text in shown)


def test_the_token_is_not_in_the_error_of_an_answer() -> None:
    operation = update_voice(VoiceUpdate(token=f"{_MARK}-a"))

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(operation, 200, {}, b"not json")

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_body_of_exactly_8192_bytes_is_within_the_limit() -> None:
    # {"token":"..."} has 12 bytes besides the token, and a quotation mark takes two.
    update = VoiceUpdate(token='"' * ((8192 - 12) // 2))
    operation = update_voice(update)

    assert len(_content(operation)) == 8192
    assert operation.body_limit == 8192


def test_a_token_of_4096_quotation_marks_makes_a_body_above_the_limit() -> None:
    operation = update_voice(VoiceUpdate(token='"' * 4096))

    assert len(_content(operation)) == 8204
    assert operation.body_limit == 8192


@pytest.mark.parametrize("content", [b'{"ok":true}', b'{"ok": true, "x": 1}'])
def test_an_answer_with_ok_is_nothing(content: bytes) -> None:
    operation = update_voice(VoiceUpdate(wake_word=True))

    assert read_answer(operation, 200, {}, content) is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        b'{"ok":false}',
        b'{"ok":1}',
        b'{"ok":"true"}',
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
    ],
)
def test_an_answer_without_ok_is_an_invalid_response(content: bytes) -> None:
    operation = update_voice(VoiceUpdate(wake_word=True))

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(operation, 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "voiceUnavailable", ConflictError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (405, "methodNotAllowed", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    operation = update_voice(VoiceUpdate(wake_word=True))

    with pytest.raises(error) as caught:
        read_answer(operation, status, {}, _error(code))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code


def test_a_422_names_the_field() -> None:
    operation = update_voice(VoiceUpdate(url="http://h", token="t"))

    with pytest.raises(InvalidValueError) as caught:
        read_answer(
            operation,
            422,
            {},
            _error("validationFailed", "new address needs the token", "token"),
        )

    assert caught.value.field == "token"
    assert caught.value.code == "validationFailed"
