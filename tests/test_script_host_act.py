"""Tests for ``script_host.act`` of both clients."""

import base64
import inspect
import json
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AsyncScriptHostResource,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    InvalidValueError,
    NotFoundError,
    ScriptHostResource,
    UnsupportedFeatureError,
)
from awtrixng._requests.base import BodyLimit
from awtrixng._requests.script_host import act_script_host
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve

_PATH = "/api/v1/scripthost/act"
_CAPABILITIES = "/api/v1/capabilities"
_KEY = "5519aa-made-up-key-for-the-test"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
_ALLOWED = [ESP32_CAPABILITIES, _ESP32S3, LINUX_CAPABILITIES, _NEWER]
_ALLOWED_IDS = ["esp32", "esp32s3", "linux", "unknown"]


class _Clock:
    """A handler that answers the capabilities and the act."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = LINUX_CAPABILITIES,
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
        return httpx.Response(200, json={"ok": True})

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _act(
    clock: Driver, key: str | SecretStr, act: str, /, **fields: object
) -> object:
    return await resolve(clock.client.script_host.act(key, act, **fields))


def test_the_signatures_take_the_key_and_the_act_by_position_only() -> None:
    for cls in (ScriptHostResource, AsyncScriptHostResource):
        parameters = inspect.signature(cls.act, eval_str=True).parameters

        assert list(parameters) == ["self", "key", "act", "fields"]
        assert parameters["key"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["act"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["fields"].kind is inspect.Parameter.VAR_KEYWORD
        assert inspect.signature(cls.act, eval_str=True).return_annotation is None


def test_the_coroutine_is_async_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(ScriptHostResource.act)
    assert inspect.iscoroutinefunction(AsyncScriptHostResource.act)


def test_the_docstring_says_that_the_feature_is_experimental_and_low_level() -> None:
    for cls in (ScriptHostResource, AsyncScriptHostResource):
        assert cls.act.__doc__ is not None
        assert "EXPERIMENTAL" in cls.act.__doc__
        assert "low level" in cls.act.__doc__
        assert "kept nowhere" in cls.act.__doc__


def test_the_builder_makes_a_post_with_the_key_as_a_bearer() -> None:
    operation = act_script_host(_KEY, "next")

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert operation.json_body == {"act": "next"}
    assert operation.bearer == SecretStr(_KEY)
    assert operation.auth is None
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is not None
    assert operation.requires.platforms == {"esp32", "esp32s3", "linux"}
    assert operation.requires.flags == frozenset()
    assert _KEY not in repr(operation)


async def test_the_body_holds_the_act_first_and_the_fields_in_the_given_order(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _act(clock, _KEY, "press", button=1, app="a")

    assert result is None
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b'{"act":"press","button":1,"app":"a"}'
    assert request.headers["content-type"] == "application/json"


async def test_an_act_without_fields_sends_the_act_only(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _act(clock, _KEY, "next")

    (request,) = handler.sent
    assert request.content == b'{"act":"next"}'


async def test_values_are_sent_as_given(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    sound = {"melody": "x", "loop": False, "list": [1, 2.5, None]}

    await _act(clock, _KEY, "sound", script="s", action="play", sound=sound)
    await _act(clock, _KEY, "hold", hold=True)
    await _act(clock, _KEY, "notify", script="s", notification={"text": "\u00fc"})

    bodies = [json.loads(request.content) for request in handler.sent]
    assert bodies == [
        {"act": "sound", "script": "s", "action": "play", "sound": sound},
        {"act": "hold", "hold": True},
        {"act": "notify", "script": "s", "notification": {"text": "\u00fc"}},
    ]


async def test_the_key_is_the_bearer_and_is_not_in_the_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _act(clock, _KEY, "next")

    (request,) = handler.sent
    assert request.headers.get_list("authorization") == [f"Bearer {_KEY}"]
    assert _KEY.encode() not in request.content
    assert _KEY not in str(request.url)


async def test_a_str_and_a_secret_str_send_the_same_header(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    secret = SecretStr(_KEY)

    await _act(clock, _KEY, "next")
    await _act(clock, secret, "next")

    first, second = handler.sent
    assert first.headers["authorization"] == second.headers["authorization"]
    assert secret.get_secret_value() == _KEY


async def test_the_login_of_the_client_goes_with_the_capabilities_only(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="hunter2")
    basic = "Basic " + base64.b64encode(b"admin:hunter2").decode()

    await _act(clock, _KEY, "next")

    capabilities, act = handler.requests
    assert capabilities.url.path == _CAPABILITIES
    assert capabilities.headers.get_list("authorization") == [basic]
    assert act.headers.get_list("authorization") == [f"Bearer {_KEY}"]


async def test_the_capabilities_are_read_once_and_then_the_act(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _act(clock, _KEY, "next")
    await _act(clock, _KEY, "previous")

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize("capabilities", _ALLOWED, ids=_ALLOWED_IDS)
async def test_an_esp32_an_esp32s3_linux_and_an_unknown_platform_are_let_through(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _act(clock, _KEY, "next")

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_tc002_is_refused_before_any_request_for_the_act(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _act(clock, _KEY, "next")

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the script host actions"
    assert caught.value.platform == "tc002"
    assert str(caught.value) == (
        "the script host actions is not supported on platform tc002"
    )
    assert _KEY not in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (422, "validationFailed", InvalidValueError),
    ],
)
async def test_an_error_answer_raises_its_error_without_the_key(
    connect: Connect, status: int, code: str, error: type[Exception]
) -> None:
    handler = _Clock(answer=error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(error) as caught:
        await _act(clock, _KEY, "next")

    assert type(caught.value) is error
    assert getattr(caught.value, "status", None) == status
    assert getattr(caught.value, "code", None) == code
    assert getattr(caught.value, "field", None) == "name"
    shown = [str(caught.value), repr(caught.value), *map(str, caught.value.args)]
    assert not any(_KEY in text for text in shown)


async def test_a_405_is_an_error_of_the_clock(connect: Connect) -> None:
    answer = httpx.Response(
        405,
        json={"error": {"code": "methodNotAllowed", "message": "allowed: POST"}},
    )
    handler = _Clock(answer=answer)
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _act(clock, _KEY, "next")

    assert type(caught.value) is ApiError
    assert caught.value.status == 405
    assert caught.value.code == "methodNotAllowed"


async def test_a_404_does_not_read_the_capabilities_again(connect: Connect) -> None:
    handler = _Clock(answer=error_answer(404, "notFound"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _act(clock, _KEY, "show", app="x")

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_an_answer_without_ok_is_an_invalid_response(connect: Connect) -> None:
    handler = _Clock(answer=httpx.Response(200, json={"ok": False}))
    clock = connect(handler)

    with pytest.raises(Exception, match="the answer with status 200") as caught:
        await _act(clock, _KEY, "next")

    assert type(caught.value).__name__ == "InvalidResponseError"


async def test_a_busy_clock_is_asked_again_with_the_same_key(
    connect: Connect,
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        calls.append(request)
        if len(calls) == 1:
            return error_answer(503, "serviceBusy", {"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    clock = connect(handler)

    await _act(clock, _KEY, "next")

    assert [c.headers.get_list("authorization") for c in calls] == [
        [f"Bearer {_KEY}"]
    ] * 2
    assert clock.sleeps == [1.0]


async def test_a_busy_clock_that_stays_busy_raises_the_error(
    connect: Connect,
) -> None:
    handler = _Clock(answer=error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=1)

    with pytest.raises(DeviceBusyError):
        await _act(clock, _KEY, "next")

    assert len(handler.sent) == 2


@pytest.mark.parametrize(
    ("key", "act", "fields", "error", "message"),
    [
        (None, "next", {}, TypeError, "key must be a str or SecretStr"),
        (5, "next", {}, TypeError, "key must be a str or SecretStr"),
        (b"k", "next", {}, TypeError, "key must be a str or SecretStr"),
        ("", "next", {}, ValueError, "key must not be empty"),
        (SecretStr(""), "next", {}, ValueError, "key must not be empty"),
        ("a b", "next", {}, ValueError, "key must be made of visible ASCII"),
        (" k", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\r\nX: 1", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\n", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\x00", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\t", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\x7f", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\u00fc", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k\ud800", "next", {}, ValueError, "key must be made of visible ASCII"),
        ("k", None, {}, TypeError, "act must be a str"),
        ("k", 5, {}, TypeError, "act must be a str"),
        ("k", b"next", {}, TypeError, "act must be a str"),
        ("k", "", {}, ValueError, "act must not be empty"),
        ("k", "next", [("a", 1)], TypeError, "fields must be a mapping"),
        ("k", "next", {1: 2}, TypeError, "names of the fields must be str"),
        ("k", "next", {"act": "x"}, ValueError, "called act or key"),
        ("k", "next", {"key": "x"}, ValueError, "called act or key"),
        ("k", "next", {"a": object()}, ValueError, "cannot be written as JSON"),
        ("k", "next", {"a": {1, 2}}, ValueError, "cannot be written as JSON"),
        ("k", "next", {"a": float("nan")}, ValueError, "cannot be written as JSON"),
        ("k", "next", {"a": "\ud800"}, ValueError, "cannot be written as JSON"),
        ("k", "next", {"a": SecretStr("x")}, ValueError, "cannot be written as JSON"),
    ],
)
def test_an_input_that_breaks_the_request_is_refused_without_showing_it(
    key: Any, act: Any, fields: Any, error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message) as caught:
        act_script_host(key, act, fields)

    assert type(caught.value) is error
    shown = str(caught.value) + repr(caught.value)
    assert "made-up" not in shown
    assert "X: 1" not in shown
    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    "arguments",
    [(None, "next"), ("", "next"), ("a b", "next"), ("k", ""), ("k", 5)],
)
async def test_a_refused_input_sends_no_request_at_all(
    connect: Connect, arguments: tuple[Any, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises((TypeError, ValueError)):
        await _act(clock, *arguments)

    assert handler.requests == []


@pytest.mark.parametrize("name", ["act", "key"])
async def test_a_field_called_act_or_key_is_refused(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="called act or key"):
        await _act(clock, _KEY, "next", **{name: "x"})

    assert handler.requests == []


async def test_unknown_acts_and_fields_are_not_judged_by_the_library(
    connect: Connect,
) -> None:
    handler = _Clock(answer=error_answer(422, "validationFailed"))
    clock = connect(handler)

    with pytest.raises(InvalidValueError):
        await _act(clock, _KEY, "made-up-act", made_up_field=[1, {"a": None}])

    (request,) = handler.sent
    assert request.content == b'{"act":"made-up-act","made_up_field":[1,{"a":null}]}'


async def test_the_shared_secret_str_is_not_changed(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    secret = SecretStr(_KEY)

    await _act(clock, secret, "next")

    assert secret.get_secret_value() == _KEY
    assert repr(secret) == "SecretStr('**********')"
