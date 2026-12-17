"""Tests for the request that opens the session of a phone."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    GamepadRemoteSession,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.gamepad import start_remote_gamepad, stop_remote_gamepad
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-5531-wk"
_PATH = "/api/v1/gamepad/remote"
_TOKEN = "00112233445566778899aabbccddeeff"
_ANSWER = {"port": 4214, "token": _TOKEN, "player": 1, "session": 3}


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


def _error(code: str, field: str | None = None) -> bytes:
    error = {"code": code, "message": "reason"}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def test_without_arguments_the_request_is_a_post_without_a_body() -> None:
    operation = start_remote_gamepad()

    assert operation.method == "POST"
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
    assert arguments["method"] == "POST"
    assert arguments["content"] is None
    assert arguments["params"] is None


@pytest.mark.parametrize(
    ("name", "player", "body"),
    [
        ("Phone", None, '{"name":"Phone"}'),
        (None, 2, '{"player":2}'),
        ("Phone", 1, '{"name":"Phone","player":1}'),
        ("", 2, '{"name":"","player":2}'),
        ("a" * 32, None, '{"name":"' + "a" * 32 + '"}'),
        ("ä" * 32, None, '{"name":"' + "ä" * 32 + '"}'),
        ("\U0001f600" * 32, 1, '{"name":"' + "\U0001f600" * 32 + '","player":1}'),
    ],
)
def test_the_body_holds_only_the_given_keys_in_the_order_name_and_player(
    name: str | None, player: int | None, body: str
) -> None:
    operation = start_remote_gamepad(name, player)

    arguments = request_arguments(_config(), operation)
    assert arguments["content"] is not None
    assert arguments["content"].decode() == body
    assert list(json.loads(arguments["content"])) == [
        key for key, value in (("name", name), ("player", player)) if value is not None
    ]


def test_the_keywords_work_and_the_order_of_the_arguments_does_not_matter() -> None:
    operation = start_remote_gamepad(player=2, name="x")

    assert operation.json_body == {"name": "x", "player": 2}
    assert list(operation.json_body) == ["name", "player"]


def test_the_request_needs_the_flag_gamepad_remote_and_no_platform() -> None:
    requirement = start_remote_gamepad().requires

    assert requirement is not None
    assert requirement.feature == "the virtual gamepad"
    assert requirement.flags == {"gamepadRemote"}
    assert requirement.platforms == frozenset()


@pytest.mark.parametrize(
    "name",
    [5, True, 1.0, b"x", ["x"], {"a": 1}, object()],
)
def test_a_name_that_is_no_str_is_refused_with_its_type(name: Any) -> None:
    with pytest.raises(ValueError, match="name must be a str or None, not ") as caught:
        start_remote_gamepad(name=name)

    assert type(name).__name__ in str(caught.value)


@pytest.mark.parametrize(
    "name",
    [
        "a" * 33,
        f"{_MARK}" + "a" * 33,
        "ä" * 33,
        "\U0001f600" * 33,
    ],
)
def test_a_name_of_more_than_32_characters_is_refused_without_the_name(
    name: str,
) -> None:
    with pytest.raises(ValueError, match="at most 32 characters") as caught:
        start_remote_gamepad(name=name)

    assert _MARK not in str(caught.value)
    assert name not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("name", ["\ud800", f"{_MARK}\udc00", "a\ud83d"])
def test_a_name_with_a_lone_surrogate_is_refused_without_the_name(name: str) -> None:
    with pytest.raises(ValueError, match="lone surrogate") as caught:
        start_remote_gamepad(name=name)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("player", [True, False, 1.0, 2.0, "1", b"1", [1]])
def test_a_player_that_is_no_int_is_refused_with_its_type(player: Any) -> None:
    with pytest.raises(ValueError, match="player must be an int or None") as caught:
        start_remote_gamepad(player=player)

    assert type(player).__name__ in str(caught.value)


@pytest.mark.parametrize("player", [0, 3, -1, 2**32, 10**12])
def test_a_player_that_is_not_1_or_2_is_refused_without_the_value(
    player: int,
) -> None:
    with pytest.raises(ValueError, match="player must be 1 or 2") as caught:
        start_remote_gamepad(player=player)

    assert str(player) not in str(caught.value)


def test_a_player_of_none_and_an_empty_call_are_the_same_request() -> None:
    first = start_remote_gamepad(None, None)
    second = start_remote_gamepad()

    assert (first.method, first.path, first.json_body) == (
        second.method,
        second.path,
        second.json_body,
    )
    assert first.json_body is UNSET


def test_the_answer_is_a_session_with_a_secret_token() -> None:
    session = read_answer(start_remote_gamepad(), 200, {}, json.dumps(_ANSWER).encode())

    assert isinstance(session, GamepadRemoteSession)
    assert (session.port, session.player, session.session) == (4214, 1, 3)
    assert session.token.get_secret_value() == _TOKEN
    assert _TOKEN not in repr(session)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
        json.dumps({k: v for k, v in _ANSWER.items() if k != "token"}).encode(),
        json.dumps({**_ANSWER, "token": _TOKEN[:-1]}).encode(),
        json.dumps({**_ANSWER, "token": f"{_MARK}-{_TOKEN}"}).encode(),
        json.dumps({**_ANSWER, "token": None}).encode(),
        json.dumps({**_ANSWER, "port": "4214"}).encode(),
        json.dumps({**_ANSWER, "player": 3}).encode(),
        json.dumps({**_ANSWER, "session": 0}).encode(),
        json.dumps({**_ANSWER, "session": f"{_MARK}"}).encode(),
    ],
)
def test_an_answer_that_is_no_session_is_an_invalid_response_without_content(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(start_remote_gamepad(), 200, {}, content)

    shown = f"{caught.value!s} {caught.value!r}"
    assert _MARK not in shown
    assert _TOKEN not in shown
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "field", "error"),
    [
        (400, "invalidPlayer", "player", BadRequestError),
        (400, "invalidName", "name", BadRequestError),
        (400, "invalidJson", None, BadRequestError),
        (401, "unauthorized", None, AuthenticationError),
        (503, "unavailable", None, UnavailableError),
        (404, "notFound", None, NotFoundError),
        (405, "methodNotAllowed", None, ApiError),
    ],
)
def test_the_errors_of_the_clock_are_the_usual_ones_with_code_and_field(
    status: int, code: str, field: str | None, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(start_remote_gamepad(), status, {}, _error(code, field))

    assert caught.value.status == status
    assert caught.value.code == code
    assert caught.value.field == field


# Ending a session.


def test_ending_a_session_is_a_delete_without_a_body_and_without_a_query() -> None:
    operation = stop_remote_gamepad(7)

    assert operation.method == "DELETE"
    assert operation.path == f"{_PATH}/7"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header is None
    assert operation.drops_capabilities is False
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "DELETE"
    assert arguments["content"] is None
    assert arguments["params"] is None


@pytest.mark.parametrize("session", [1, 7, 4294967295, 10, 100])
def test_the_session_is_the_last_segment_of_the_path(session: int) -> None:
    assert stop_remote_gamepad(session).path == f"{_PATH}/{session}"


def test_ending_a_session_needs_the_flag_gamepad_remote_and_no_platform() -> None:
    requirement = stop_remote_gamepad(1).requires

    assert requirement is not None
    assert requirement.feature == "the virtual gamepad"
    assert requirement.flags == {"gamepadRemote"}
    assert requirement.platforms == frozenset()


@pytest.mark.parametrize("session", [True, False, 1.0, "7", b"7", None, [7], 7j])
def test_a_session_that_is_no_int_is_refused_with_its_type(session: Any) -> None:
    with pytest.raises(ValueError, match="session must be an int, not ") as caught:
        stop_remote_gamepad(session)

    assert type(session).__name__ in str(caught.value)


@pytest.mark.parametrize("session", [0, -1, 2**32, 2**64, 123456789012])
def test_a_session_out_of_range_is_refused_without_the_value(session: int) -> None:
    with pytest.raises(ValueError, match="between 1 and 4294967295") as caught:
        stop_remote_gamepad(session)

    assert str(session) not in str(caught.value)


def test_ending_a_session_takes_exactly_one_argument() -> None:
    with pytest.raises(TypeError):
        stop_remote_gamepad()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        stop_remote_gamepad(1, 2)  # type: ignore[call-arg]


def test_a_success_answer_returns_nothing() -> None:
    assert read_answer(stop_remote_gamepad(7), 200, {}, b'{"ok":true}') is None


@pytest.mark.parametrize(
    "content",
    [b"", b"null", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}', b"not json"],
)
def test_an_answer_that_is_no_success_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(stop_remote_gamepad(7), 200, {}, content)

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (404, "notFound", NotFoundError),
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
def test_the_errors_of_ending_a_session_are_the_usual_ones(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(stop_remote_gamepad(7), status, {}, _error(code))

    assert caught.value.status == status
    assert caught.value.code == code
