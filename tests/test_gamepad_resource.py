"""Tests for the methods of ``gamepad`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncGamepadResource,
    AuthenticationError,
    ConflictError,
    GamepadResource,
    GamepadState,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_STATE_PATH = "/api/v1/gamepad"
_PAIR_PATH = "/api/v1/gamepad/pair"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-8842-vt"
# What awtrix-linux reported: the gamepad and the remotes, and no ble.
_GAMEPAD = {**LINUX_CAPABILITIES, "gamepad": True, "gamepadRemote": True}
_NO_GAMEPAD = {**LINUX_CAPABILITIES, "gamepad": False}
# A clock with Bluetooth, which awtrix-linux does not report.
_BLUETOOTH = {**_GAMEPAD, "ble": True}
_NO_BLE = {**_GAMEPAD, "ble": False}
_EMPTY: dict[str, Any] = {
    "id": 1,
    "state": "unpaired",
    "name": "",
    "address": "",
    "player": None,
}
_UNPAIRED: dict[str, Any] = {
    "devices": [_EMPTY, {**_EMPTY, "id": 2}],
    "remotes": [],
}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = _GAMEPAD,
    ) -> None:
        self.answer = answer
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        if self.answer is not None:
            return self.answer
        return httpx.Response(200, json=_UNPAIRED)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _state(clock: Driver) -> GamepadState:
    return await resolve(clock.client.gamepad.state())


@pytest.mark.parametrize("name", ["GamepadResource", "AsyncGamepadResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_the_documented_methods() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {
            "state",
            "pair",
            "forget",
            "remote",
            "start_remote",
            "stop_remote",
        }


def test_state_takes_no_argument_and_returns_the_state() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        signature = inspect.signature(cls.state, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is GamepadState


def test_state_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(GamepadResource.state)
    assert inspect.iscoroutinefunction(AsyncGamepadResource.state)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        doc = cls.state.__doc__
        assert doc is not None
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = (
        GamepadResource if isinstance(clock, SyncDriver) else AsyncGamepadResource
    )
    assert type(clock.client.gamepad) is expected


async def test_a_read_sends_one_get_without_a_query_or_a_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    state = await _state(clock)

    assert isinstance(state, GamepadState)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _STATE_PATH
    assert request.url.query == b""
    assert request.content == b""
    assert [device.state for device in state.devices] == ["unpaired", "unpaired"]
    assert state.remotes == []


async def test_the_capabilities_are_read_once_and_then_the_state(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _state(clock)
    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _STATE_PATH, _STATE_PATH]


async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_GAMEPAD)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the gamepad state"
    assert caught.value.platform == "linux"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_flag_decides_and_no_platform_is_named(connect: Connect) -> None:
    handler = _Clock(capabilities={**TC002_CAPABILITIES, "gamepad": True})
    clock = connect(handler)

    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _STATE_PATH]


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [_GAMEPAD, _NO_GAMEPAD]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _state(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_GAMEPAD)
        return answers.pop(0) if answers else httpx.Response(200, json=_UNPAIRED)

    clock = connect(handler)

    assert len((await _state(clock)).devices) == 2
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _state(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _state(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"remotes": []}),
        lambda: httpx.Response(
            200, json={"devices": [{**_EMPTY, "name": [_MARK], "address": _MARK}]}
        ),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _state(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


_PAIRED = {"ok": True, "id": 2}


class _Bluetooth(_Clock):
    """A clock with Bluetooth, that pairs into the slot 2."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = _BLUETOOTH,
    ) -> None:
        super().__init__(answer, capabilities)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and self.answer is None:
            self.requests.append(request)
            return httpx.Response(200, json=_PAIRED)
        return super().__call__(request)


async def _pair(clock: Driver) -> int:
    return await resolve(clock.client.gamepad.pair())


async def test_pairing_sends_one_post_without_a_body_or_a_query(
    connect: Connect,
) -> None:
    handler = _Bluetooth()
    clock = connect(handler)

    slot = await _pair(clock)

    assert slot == 2
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.path == _PAIR_PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers


async def test_pairing_reads_the_capabilities_once_and_then_pairs_each_time(
    connect: Connect,
) -> None:
    handler = _Bluetooth()
    clock = connect(handler)

    await _pair(clock)
    await _pair(clock)

    assert handler.paths == [_CAPABILITIES, _PAIR_PATH, _PAIR_PATH]


@pytest.mark.parametrize(
    "capabilities",
    [_GAMEPAD, _NO_BLE, {**_BLUETOOTH, "gamepad": False}, LINUX_CAPABILITIES],
    ids=["no-ble", "ble-false", "gamepad-false", "linux"],
)
async def test_a_clock_without_both_flags_is_refused_before_the_request(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Bluetooth(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _pair(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "pairing a gamepad"


async def test_no_platform_is_named_for_pairing(connect: Connect) -> None:
    handler = _Bluetooth(capabilities={**TC002_CAPABILITIES, **_BLUETOOTH})
    clock = connect(handler)

    assert await _pair(clock) == 2


async def test_a_404_after_ble_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [_BLUETOOTH, _NO_BLE]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _pair(clock)


async def test_a_404_with_the_flags_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    # The answer of awtrix-linux without ble, with the flag forced on by a transport.
    clock = connect(_Bluetooth(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _pair(clock)


async def test_a_full_clock_raises_a_conflict_error_that_is_not_asked_again(
    connect: Connect,
) -> None:
    handler = _Bluetooth(error_answer(409, "gamepadsFull"))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _pair(clock)

    assert caught.value.status == 409
    assert caught.value.code == "gamepadsFull"
    assert type(caught.value) is ConflictError
    assert len(handler.sent) == 1


async def test_a_clock_without_bluetooth_running_is_not_asked_again(
    connect: Connect,
) -> None:
    handler = _Bluetooth(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError) as caught:
        await _pair(clock)

    assert caught.value.code == "unavailable"
    assert len(handler.sent) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_for_the_pairing(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_BLUETOOTH)
        return answers.pop(0) if answers else httpx.Response(200, json=_PAIRED)

    clock = connect(handler)

    assert await _pair(clock) == 2
    assert len(clock.sleeps) == 1


async def test_a_wrong_login_is_an_authentication_error(connect: Connect) -> None:
    clock = connect(_Bluetooth(error_answer(401, "unauthorized")))

    with pytest.raises(AuthenticationError):
        await _pair(clock)


@pytest.mark.parametrize(
    "body",
    [{"ok": True}, {"ok": True, "id": 3}, {"ok": True, "id": True}, {"id": 1}],
    ids=["no-id", "id-3", "bool", "no-ok"],
)
async def test_an_answer_without_a_slot_is_an_invalid_response(
    connect: Connect, body: dict[str, Any]
) -> None:
    clock = connect(_Bluetooth(httpx.Response(200, json=body)))

    with pytest.raises(InvalidResponseError):
        await _pair(clock)


async def _forget(clock: Driver, slot: Any) -> object:
    result: object = await resolve(clock.client.gamepad.forget(slot))
    return result


class _Forgetting(_Bluetooth):
    """A clock with Bluetooth that answers a delete with success."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE" and self.answer is None:
            self.requests.append(request)
            return httpx.Response(200, json={"ok": True})
        return super().__call__(request)


@pytest.mark.parametrize("slot", [1, 2])
async def test_forgetting_sends_one_delete_without_a_body_or_a_query(
    connect: Connect, slot: int
) -> None:
    handler = _Forgetting()
    clock = connect(handler)

    assert await _forget(clock, slot) is None

    (request,) = handler.sent
    assert request.method == "DELETE"
    assert request.url.path == f"/api/v1/gamepad/{slot}"
    assert request.url.query == b""
    assert request.content == b""
    assert handler.paths[0] == _CAPABILITIES


async def test_an_empty_slot_is_forgotten_without_a_check_beforehand(
    connect: Connect,
) -> None:
    handler = _Forgetting()
    clock = connect(handler)

    await _forget(clock, 2)

    assert [request.method for request in handler.sent] == ["DELETE"]


@pytest.mark.parametrize(
    "capabilities",
    [_GAMEPAD, _NO_BLE, {**_BLUETOOTH, "gamepad": False}, LINUX_CAPABILITIES],
    ids=["no-ble", "ble-false", "gamepad-false", "linux"],
)
async def test_a_clock_without_both_flags_is_refused_before_the_delete(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Forgetting(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _forget(clock, 1)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "forgetting a gamepad"


@pytest.mark.parametrize("slot", [None, True, 0, 3, "1", 1.0])
async def test_a_slot_that_is_wrong_raises_before_any_request(
    connect: Connect, slot: Any
) -> None:
    handler = _Forgetting()
    clock = connect(handler)

    with pytest.raises(ValueError, match="slot must be"):
        await _forget(clock, slot)

    assert handler.requests == []


async def test_a_404_after_ble_was_dropped_is_an_unsupported_feature_for_forgetting(
    connect: Connect,
) -> None:
    capabilities = [_BLUETOOTH, _NO_BLE]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _forget(clock, 1)


async def test_a_404_with_the_flags_still_set_is_a_not_found_error_for_forgetting(
    connect: Connect,
) -> None:
    clock = connect(_Forgetting(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError) as caught:
        await _forget(clock, 1)

    assert type(caught.value) is NotFoundError


async def test_a_clock_without_bluetooth_running_is_not_asked_again_to_forget(
    connect: Connect,
) -> None:
    handler = _Forgetting(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _forget(clock, 1)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_to_forget(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_BLUETOOTH)
        return answers.pop(0) if answers else httpx.Response(200, json={"ok": True})

    clock = connect(handler)

    await _forget(clock, 1)

    assert len(clock.sleeps) == 1


async def test_a_wrong_login_is_an_authentication_error_for_forgetting(
    connect: Connect,
) -> None:
    clock = connect(_Forgetting(error_answer(401, "unauthorized")))

    with pytest.raises(AuthenticationError):
        await _forget(clock, 1)


async def test_an_answer_without_ok_is_an_invalid_response_for_forgetting(
    connect: Connect,
) -> None:
    clock = connect(_Forgetting(httpx.Response(200, json={"ok": False})))

    with pytest.raises(InvalidResponseError):
        await _forget(clock, 1)


def test_forget_takes_the_slot_by_position_or_by_name_and_returns_none() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        signature = inspect.signature(cls.forget, eval_str=True)

        assert list(signature.parameters) == ["self", "slot"]
        assert signature.parameters["slot"].annotation is int
        assert signature.return_annotation is None
