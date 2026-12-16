"""Tests for the request that starts the voice assistant."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.voice import start_voice
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-6613-wk"
_PATH = "/api/v1/voice/start"


def _config(*, allow: bool = True, host: str = "clock.invalid") -> Any:
    return client_config(
        host,
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=allow,
    )


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_start_is_a_post_without_a_body_and_without_a_query() -> None:
    operation = start_voice()

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-Voice"
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_start_needs_the_flag_voice_and_no_platform() -> None:
    requirement = start_voice().requires

    assert requirement is not None
    assert requirement.feature == "starting the voice assistant"
    assert requirement.flags == {"voice"}
    assert requirement.platforms == frozenset()


def test_the_start_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        start_voice(1)  # type: ignore[call-arg]


def test_the_request_has_no_body_and_no_content_type() -> None:
    arguments = request_arguments(_config(), start_voice())

    assert arguments["method"] == "POST"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments["headers"] == {
        "X-Awtrix-Voice": "1",
        "Origin": "http://clock.invalid",
    }


def test_the_origin_names_the_clock_with_its_port() -> None:
    arguments = request_arguments(_config(host="[::1]:8080"), start_voice())

    assert arguments["headers"]["Origin"] == "http://[::1]:8080"


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), start_voice())


def test_an_answer_with_ok_is_nothing() -> None:
    assert read_answer(start_voice(), 200, {}, b'{"ok":true}') is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        b'{"ok":false}',
        b'{"ok":1}',
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
    ],
)
def test_an_answer_without_ok_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(start_voice(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "voiceUnavailable", ConflictError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(start_voice(), status, {}, _error(code, "assistant not ready"))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code


def test_a_409_keeps_its_code_and_message_in_the_usual_error() -> None:
    with pytest.raises(ConflictError) as caught:
        read_answer(
            start_voice(), 409, {}, _error("voiceUnavailable", "assistant not ready")
        )

    assert caught.value.code == "voiceUnavailable"
    assert caught.value.message == "assistant not ready"
