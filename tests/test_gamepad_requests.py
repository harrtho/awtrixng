"""Tests for the requests about the gamepads."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ConflictError,
    GamepadState,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.gamepad import forget_gamepad, get_gamepad, pair_gamepad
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


_PAIR_PATH = "/api/v1/gamepad/pair"


def test_pairing_is_a_post_without_a_body_a_query_or_a_header() -> None:
    operation = pair_gamepad()

    assert operation.method == "POST"
    assert operation.path == _PAIR_PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "POST"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments.get("json") is None


def test_pairing_needs_the_flags_gamepad_and_ble_and_no_platform() -> None:
    requirement = pair_gamepad().requires

    assert requirement is not None
    assert requirement.feature == "pairing a gamepad"
    assert requirement.flags == {"gamepad", "ble"}
    assert requirement.platforms == frozenset()


def test_pairing_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        pair_gamepad(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("slot", [1, 2])
def test_the_answer_is_the_slot(slot: int) -> None:
    answer = _answer({"ok": True, "id": slot})

    assert read_answer(pair_gamepad(), 200, {}, answer) == slot


def test_an_answer_with_more_keys_is_read() -> None:
    answer = _answer({"ok": True, "id": 2, "later": 1})

    assert read_answer(pair_gamepad(), 200, {}, answer) == 2


@pytest.mark.parametrize(
    "body",
    [
        {"ok": True},
        {"ok": True, "id": None},
        {"ok": True, "id": True},
        {"ok": True, "id": False},
        {"ok": True, "id": 0},
        {"ok": True, "id": 3},
        {"ok": True, "id": -1},
        {"ok": True, "id": 1.0},
        {"ok": True, "id": "1"},
        {"ok": True, "id": [1]},
        {"ok": False, "id": 1},
        {"id": 1},
        {"ok": "true", "id": 1},
        {"ok": True, "id": f"{_MARK}-id"},
        [],
        None,
        "text",
        1,
    ],
)
def test_an_answer_without_a_slot_of_one_or_two_is_an_invalid_response(
    body: object,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(pair_gamepad(), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _PAIR_PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("content", [b"", b"not json", b'{"ok": ', b"<html></html>"])
def test_an_answer_that_is_no_json_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(pair_gamepad(), 200, {}, content)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (409, "gamepadsFull", ConflictError),
        (503, "unavailable", UnavailableError),
        (500, "internal", ApiError),
    ],
)
def test_the_errors_of_pairing_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(pair_gamepad(), status, {}, _error(code, "no free slot"))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code


def test_a_full_clock_is_a_plain_conflict_error_with_its_code() -> None:
    with pytest.raises(ConflictError) as caught:
        read_answer(pair_gamepad(), 409, {}, _error("gamepadsFull", "no free slot"))

    assert caught.value.code == "gamepadsFull"


_NOT_SLOTS: list[Any] = [
    None,
    True,
    False,
    0,
    3,
    -1,
    10,
    1.0,
    2.0,
    "1",
    "2",
    "",
    [],
    [1],
    {},
    b"1",
]


@pytest.mark.parametrize("slot", [1, 2])
def test_forgetting_is_a_delete_without_a_body_or_a_query(slot: int) -> None:
    operation = forget_gamepad(slot)

    assert operation.method == "DELETE"
    assert operation.path == f"/api/v1/gamepad/{slot}"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.drops_capabilities is False
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "DELETE"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_forgetting_needs_the_flags_gamepad_and_ble_and_no_platform() -> None:
    requirement = forget_gamepad(1).requires

    assert requirement is not None
    assert requirement.feature == "forgetting a gamepad"
    assert requirement.flags == {"gamepad", "ble"}
    assert requirement.platforms == frozenset()


@pytest.mark.parametrize("value", _NOT_SLOTS)
def test_a_slot_that_is_not_one_or_two_is_refused_without_its_value(
    value: Any,
) -> None:
    with pytest.raises(ValueError, match="slot must be") as caught:
        forget_gamepad(value)

    assert type(caught.value) is ValueError
    assert str(caught.value) in {
        "slot must be 1 or 2",
        f"slot must be an int, not {type(value).__name__}",
    }


def test_a_slot_of_another_type_is_refused_with_the_name_of_its_type() -> None:
    with pytest.raises(ValueError, match="slot must be an int, not str") as caught:
        forget_gamepad(f"{_MARK}-slot")  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)


@pytest.mark.parametrize("value", [0, 3, 99, -7])
def test_a_slot_out_of_range_is_refused_without_its_number(value: int) -> None:
    with pytest.raises(ValueError, match="slot must be 1 or 2") as caught:
        forget_gamepad(value)

    assert str(value) not in str(caught.value)


def test_a_slot_can_be_given_by_name_and_by_position() -> None:
    assert forget_gamepad(slot=2).path == forget_gamepad(2).path


def test_forgetting_needs_the_slot() -> None:
    with pytest.raises(TypeError):
        forget_gamepad()  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "body", [{"ok": True}, {"ok": True, "later": 1}], ids=["plain", "more"]
)
def test_a_success_answer_gives_none(body: dict[str, Any]) -> None:
    assert read_answer(forget_gamepad(1), 200, {}, _answer(body)) is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"{}",
        b"[]",
        b"null",
        _answer({"ok": False}),
        _answer({"ok": "true"}),
        _answer({"ok": 1}),
        b"<html>" + _MARK.encode() + b"</html>",
    ],
)
def test_an_answer_that_does_not_say_ok_is_an_invalid_response(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(forget_gamepad(1), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert "/api/v1/gamepad/1" in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (503, "unavailable", UnavailableError),
        (500, "internal", ApiError),
    ],
)
def test_the_errors_of_forgetting_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(forget_gamepad(2), status, {}, _error(code, "no such gamepad"))

    assert type(caught.value) is error
    assert caught.value.status == status
