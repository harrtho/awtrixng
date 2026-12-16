"""Tests for the requests about the voice assistant of the clock."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    VoiceState,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.voice import get_voice
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-6613-wk"
_PATH = "/api/v1/voice"


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _body(**changes: Any) -> dict[str, Any]:
    return {
        "config": {
            "enabled": True,
            "wakeWord": False,
            "wakeSensitivity": "normal",
            "wakeCutoff": None,
            "assistant": "ha",
            "url": "http://home.invalid:8123",
            "pipeline": "",
            "device": "",
            "tokenSet": True,
        },
        "state": "ready",
        "error": "",
        "lastError": "",
        "wakeWordAvailable": True,
        "wakeListening": False,
        "assistantApps": [],
        "pipelines": [],
        **changes,
    }


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_state_is_a_get_without_a_body_and_without_a_query() -> None:
    operation = get_voice()

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments["headers"] == {}


def test_the_state_needs_the_flag_voice_and_no_platform() -> None:
    requirement = get_voice().requires

    assert requirement is not None
    assert requirement.feature == "the voice assistant state"
    assert requirement.flags == {"voice"}
    assert requirement.platforms == frozenset()


def test_the_state_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        get_voice(1)  # type: ignore[call-arg]


def test_the_answer_is_a_voice_state() -> None:
    state = read_answer(get_voice(), 200, {}, _answer(_body()))

    assert isinstance(state, VoiceState)
    assert state.state == "ready"
    assert state.config.assistant == "ha"
    assert state.config.token_set is True


def test_the_representation_of_the_operation_shows_nothing_of_the_answer() -> None:
    assert _MARK not in repr(get_voice())


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"5",
        b"{}",
        b"not json",
        b'{"a": ',
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"config": _body()["config"]}),
        _answer({k: v for k, v in _body().items() if k != "config"}),
    ],
)
def test_an_answer_that_is_no_state_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_voice(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        _body(state=[_MARK]),
        _body(error={"a": _MARK}),
        _body(assistantApps=f"{_MARK}-app"),
        _body(assistantApps=[1, _MARK]),
        _body(pipelines=[f"{_MARK}-pipeline"]),
        _body(config={**_body()["config"], "url": [_MARK]}),
        _body(config={**_body()["config"], "wakeCutoff": f"{_MARK}-x"}),
        _body(config=f"{_MARK}-config"),
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: object,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_voice(), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
        (418, "teapot", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(get_voice(), status, {}, _error(code))

    assert caught.value.status == status
