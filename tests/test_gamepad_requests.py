"""Tests for the requests about the gamepads."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    GamepadState,
    InvalidResponseError,
    NotFoundError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.gamepad import get_gamepad
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-8842-vt"
_PATH = "/api/v1/gamepad"
_EMPTY = {"id": 1, "state": "unpaired", "name": "", "address": "", "player": None}
_UNPAIRED = {"devices": [_EMPTY, {**_EMPTY, "id": 2}], "remotes": []}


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


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_state_is_a_get_without_a_body_and_without_a_query() -> None:
    operation = get_gamepad()

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_state_needs_the_flag_gamepad_and_no_platform() -> None:
    requirement = get_gamepad().requires

    assert requirement is not None
    assert requirement.feature == "the gamepad state"
    assert requirement.flags == {"gamepad"}
    assert requirement.platforms == frozenset()


def test_the_state_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        get_gamepad(1)  # type: ignore[call-arg]


def test_the_answer_is_a_gamepad_state() -> None:
    state = read_answer(get_gamepad(), 200, {}, _answer(_UNPAIRED))

    assert isinstance(state, GamepadState)
    assert [device.id for device in state.devices] == [1, 2]
    assert state.remotes == []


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
        _answer({"remotes": []}),
        _answer({"devices": None}),
    ],
)
def test_an_answer_that_is_no_state_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_gamepad(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        {"devices": [{**_EMPTY, "name": [_MARK]}]},
        {"devices": [{**_EMPTY, "address": {"a": _MARK}}]},
        {"devices": [{**_EMPTY, "state": 5, "name": _MARK}]},
        {"devices": [{**_EMPTY, "player": f"{_MARK}-p"}]},
        {"devices": f"{_MARK}-devices"},
        {"devices": [], "remotes": [{"session": 1, "name": [_MARK], "player": 1}]},
        {"devices": [], "remotes": f"{_MARK}-remotes"},
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: dict[str, Any],
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_gamepad(), 200, {}, _answer(body))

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
        read_answer(get_gamepad(), status, {}, _error(code))

    assert caught.value.status == status
