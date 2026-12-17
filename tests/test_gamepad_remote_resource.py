"""Tests for ``gamepad.start_remote`` of both clients."""

import inspect
import json
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncGamepadResource,
    AuthenticationError,
    BadRequestError,
    GamepadRemoteSession,
    GamepadResource,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve

_PATH = "/api/v1/gamepad/remote"
_CAPABILITIES = "/api/v1/capabilities"
_TOKEN = "00112233445566778899aabbccddeeff"
_SESSION = {"port": 4214, "token": _TOKEN, "player": 2, "session": 5}
_FLAG = {**LINUX_CAPABILITIES, "gamepadRemote": True}
_NO_FLAG = {**LINUX_CAPABILITIES, "gamepadRemote": False}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = _FLAG,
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
        return httpx.Response(200, json=_SESSION)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _start(
    clock: Driver, name: str | None = None, player: int | None = None
) -> GamepadRemoteSession:
    return await resolve(clock.client.gamepad.start_remote(name, player))


def test_start_remote_has_the_documented_signature() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        signature = inspect.signature(cls.start_remote, eval_str=True)

        assert list(signature.parameters) == ["self", "name", "player"]
        assert signature.parameters["name"].default is None
        assert signature.parameters["player"].default is None
        assert signature.return_annotation is GamepadRemoteSession


def test_start_remote_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(GamepadResource.start_remote)
    assert inspect.iscoroutinefunction(AsyncGamepadResource.start_remote)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        doc = cls.start_remote.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "secret" in doc


async def test_a_call_without_arguments_sends_one_post_without_a_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    session = await _start(clock)

    assert isinstance(session, GamepadRemoteSession)
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert (session.port, session.player, session.session) == (4214, 2, 5)
    assert session.token.get_secret_value() == _TOKEN
    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_name_and_a_player_are_sent_as_a_json_body(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _start(clock, "Probe", 2)

    (request,) = handler.sent
    assert request.content == b'{"name":"Probe","player":2}'
    assert request.headers["content-type"] == "application/json"


async def test_only_a_name_is_sent_if_there_is_no_player(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _start(clock, "Probe")

    assert handler.sent[0].content == b'{"name":"Probe"}'


@pytest.mark.parametrize(
    ("name", "player"),
    [(5, None), ("a" * 33, None), ("\ud800", None), (None, True), (None, 3)],
)
async def test_a_wrong_argument_raises_before_any_request(
    connect: Connect, name: Any, player: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"(name|player) must"):
        await _start(clock, name, player)

    assert handler.requests == []


@pytest.mark.parametrize(
    "capabilities",
    [
        _NO_FLAG,
        LINUX_CAPABILITIES,
        {**ESP32_CAPABILITIES, "gamepadRemote": False},
        {**TC002_CAPABILITIES, "gamepadRemote": False},
        {**LINUX_CAPABILITIES, "gamepad": True},
    ],
    ids=["linux-false", "linux-absent", "esp32", "tc002", "gamepad-only"],
)
async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _start(clock, "x", 1)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the virtual gamepad"


@pytest.mark.parametrize(
    "capabilities",
    [
        {**LINUX_CAPABILITIES, "gamepadRemote": True},
        {**ESP32_CAPABILITIES, "gamepadRemote": True},
        {**TC002_CAPABILITIES, "gamepadRemote": True},
    ],
    ids=["linux", "esp32", "tc002"],
)
async def test_the_flag_alone_decides_and_no_platform_is_named(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _start(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_capabilities_are_read_once(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _start(clock)
    await _start(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_404_after_the_flag_was_dropped_reads_the_capabilities_again(
    connect: Connect,
) -> None:
    capabilities = [_FLAG, _NO_FLAG]
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _start(clock)

    assert paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(404, "notFound"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _start(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


@pytest.mark.parametrize(
    ("code", "field"), [("invalidPlayer", "player"), ("invalidName", "name")]
)
async def test_a_400_is_a_bad_request_with_its_code_and_field(
    connect: Connect, code: str, field: str
) -> None:
    body = {"error": {"code": code, "message": "reason", "field": field}}
    clock = connect(_Clock(httpx.Response(400, json=body)))

    with pytest.raises(BadRequestError) as caught:
        await _start(clock)

    assert (caught.value.status, caught.value.code, caught.value.field) == (
        400,
        code,
        field,
    )


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _start(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_FLAG)
        sent.append(request)
        return answers.pop(0) if answers else httpx.Response(200, json=_SESSION)

    clock = connect(handler)

    assert (await _start(clock)).session == 5
    assert len(sent) == 2
    assert len(clock.sleeps) == 1


async def test_a_wrong_login_is_an_authentication_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(401, "unauthorized")))

    with pytest.raises(AuthenticationError):
        await _start(clock)


@pytest.mark.parametrize(
    "content",
    [
        json.dumps({**_SESSION, "token": None}).encode(),
        json.dumps({k: v for k, v in _SESSION.items() if k != "token"}).encode(),
        json.dumps({**_SESSION, "token": "short"}).encode(),
        b"<html></html>",
        json.dumps([_SESSION]).encode(),
    ],
    ids=["null-token", "no-token", "short-token", "html", "list"],
)
async def test_an_answer_that_is_no_session_is_an_invalid_response(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError) as caught:
        await _start(clock)

    assert _TOKEN not in str(caught.value)
    assert "short" not in str(caught.value)


async def test_the_session_does_not_show_its_token(connect: Connect) -> None:
    clock = connect(_Clock())

    session = await _start(clock)

    assert _TOKEN not in repr(session)
    assert _TOKEN not in str(session)
    assert _TOKEN not in session.model_dump_json()


# Ending a session.


async def _stop(clock: Driver, session: int) -> None:
    await resolve(clock.client.gamepad.stop_remote(session))


def test_stop_remote_has_the_documented_signature() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        signature = inspect.signature(cls.stop_remote, eval_str=True)

        assert list(signature.parameters) == ["self", "session"]
        assert signature.return_annotation is None


def test_stop_remote_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(GamepadResource.stop_remote)
    assert inspect.iscoroutinefunction(AsyncGamepadResource.stop_remote)


def test_the_docstrings_of_stop_remote_separate_seen_from_upstream() -> None:
    for cls in (GamepadResource, AsyncGamepadResource):
        doc = cls.stop_remote.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc


async def test_ending_a_session_sends_one_delete_without_a_body(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json={"ok": True}))
    clock = connect(handler)

    await _stop(clock, 12)

    (request,) = handler.sent
    assert request.method == "DELETE"
    assert request.url.path == f"{_PATH}/12"
    assert request.url.query == b""
    assert request.content == b""
    assert handler.paths == [_CAPABILITIES, f"{_PATH}/12"]


@pytest.mark.parametrize("session", [True, 0, -1, 2**32, "7", 1.0, None])
async def test_a_wrong_session_raises_before_any_request(
    connect: Connect, session: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="session must"):
        await _stop(clock, session)

    assert handler.requests == []


@pytest.mark.parametrize(
    "capabilities",
    [_NO_FLAG, LINUX_CAPABILITIES, {**ESP32_CAPABILITIES, "gamepadRemote": False}],
    ids=["linux-false", "linux-absent", "esp32"],
)
async def test_a_clock_without_the_flag_is_refused_before_the_delete(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _stop(clock, 3)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the virtual gamepad"


async def test_an_unknown_session_is_a_not_found_error_with_its_message(
    connect: Connect,
) -> None:
    body = {"error": {"code": "notFound", "message": "no such session"}}
    handler = _Clock(httpx.Response(404, json=body))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _stop(clock, 3)

    assert (caught.value.status, caught.value.code) == (404, "notFound")
    assert "no such session" in str(caught.value)
    # A 404 of a route that depends on a flag reads the capabilities again once.
    assert handler.paths == [_CAPABILITIES, f"{_PATH}/3", _CAPABILITIES]


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature_for_stop(
    connect: Connect,
) -> None:
    capabilities = [_FLAG, _NO_FLAG]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _stop(clock, 3)


async def test_a_wrong_login_and_a_server_error_are_raised_when_ending(
    connect: Connect,
) -> None:
    for status, code, error in (
        (401, "unauthorized", AuthenticationError),
        (500, "internal", ApiError),
    ):
        clock = connect(_Clock(error_answer(status, code)))

        with pytest.raises(error) as caught:
            await _stop(clock, 3)

        assert caught.value.status == status


async def test_a_busy_clock_is_asked_again_when_ending(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_FLAG)
        sent.append(request)
        return answers.pop(0) if answers else httpx.Response(200, json={"ok": True})

    clock = connect(handler)

    await _stop(clock, 3)

    assert len(sent) == 2
    assert len(clock.sleeps) == 1


async def test_an_answer_that_is_no_success_is_an_invalid_response_when_ending(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": False})))

    with pytest.raises(InvalidResponseError):
        await _stop(clock, 3)
