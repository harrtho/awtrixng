"""Tests for ``system.get`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncSystemResource,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    SystemConfig,
    SystemResource,
)
from tests.answers import SYSTEM_LINUX
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/system"
_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}


class _Clock:
    """A handler that gives the secrets only if they are asked for, and notes all."""

    def __init__(self, answer: httpx.Response | None = None) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.answer is not None:
            return self.answer
        body = dict(SYSTEM_LINUX)
        if "secrets" in request.url.params:
            body.update(_SECRETS)
        return httpx.Response(200, json=body)


async def _get(clock: Driver, **arguments: Any) -> SystemConfig:
    return await resolve(clock.client.system.get(**arguments))


@pytest.mark.parametrize("name", ["SystemResource", "AsyncSystemResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_get_and_update_only() -> None:
    for cls in (SystemResource, AsyncSystemResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"get", "update"}


def test_include_secrets_is_a_keyword_only_argument_that_defaults_to_false() -> None:
    for cls in (SystemResource, AsyncSystemResource):
        signature = inspect.signature(cls.get, eval_str=True)
        parameter = signature.parameters["include_secrets"]

        assert list(signature.parameters) == ["self", "include_secrets"]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is False
        assert parameter.annotation is bool
        assert signature.return_annotation is SystemConfig


def test_the_coroutine_is_async_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SystemResource.get)
    assert inspect.iscoroutinefunction(AsyncSystemResource.get)


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = SystemResource if isinstance(clock, SyncDriver) else AsyncSystemResource
    assert type(clock.client.system) is expected


async def test_a_read_sends_one_get_without_a_query_by_default(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    config = await _get(clock)

    assert isinstance(config, SystemConfig)
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert config.wifi_pass is None
    assert config.mqtt_port == 8883


async def test_false_sends_no_query(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _get(clock, include_secrets=False)

    (request,) = handler.requests
    assert request.url.query == b""
    assert "secrets" not in str(request.url)


async def test_true_sends_exactly_secrets_equals_one_and_returns_secrets(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    config = await _get(clock, include_secrets=True)

    (request,) = handler.requests
    assert request.url.params == httpx.QueryParams({"secrets": "1"})
    assert request.url.query == b"secrets=1"
    assert request.method == "GET"
    assert config.wifi_pass is not None
    assert config.wifi_pass.get_secret_value() == _SECRETS["wifiPass"]
    assert config.script_host_key is not None
    assert config.script_host_key.get_secret_value() == _SECRETS["scriptHostKey"]
    assert _MARK not in repr(config)
    assert _MARK not in config.model_dump_json()


async def test_only_this_one_request_is_sent_and_no_capabilities_are_asked_for(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _get(clock)
    await _get(clock, include_secrets=True)

    assert [r.url.path for r in handler.requests] == [_PATH, _PATH]
    assert {r.method for r in handler.requests} == {"GET"}


@pytest.mark.parametrize("value", [None, 0, 1, "", "1", "yes", [], 1.0])
async def test_an_include_secrets_that_is_no_bool_raises_before_any_request(
    connect: Connect, value: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="include_secrets must be a bool") as caught:
        await _get(clock, include_secrets=value)

    assert handler.requests == []
    assert type(value).__name__ in str(caught.value)


async def test_a_secret_text_as_include_secrets_is_not_shown(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="include_secrets") as caught:
        await _get(clock, include_secrets=_MARK)

    assert handler.requests == []
    assert _MARK not in str(caught.value)


async def test_include_secrets_cannot_be_given_by_position(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.system.get(True))  # type: ignore[call-arg]

    assert handler.requests == []


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        return answers.pop(0) if answers else httpx.Response(200, json=SYSTEM_LINUX)

    clock = connect(handler)

    assert (await _get(clock)).mqtt_port == 8883
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internal", ApiError),
    ],
)
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect,
    status: int,
    code: str,
    error: type[ApiError],
    include_secrets: bool,
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _get(clock, include_secrets=include_secrets)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json=None),
        lambda: httpx.Response(200, json={"mqttPort": f"{_MARK}-port", **_SECRETS}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "null", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _get(clock, include_secrets=True)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


async def test_both_clients_return_the_same_config(connect: Connect) -> None:
    clock = connect(_Clock())

    plain = await _get(clock)
    secret = await _get(clock, include_secrets=True)

    assert plain.model_dump(mode="json") == SystemConfig.model_validate(
        SYSTEM_LINUX
    ).model_dump(mode="json")
    assert secret.model_fields_set - plain.model_fields_set == {
        "wifi_pass",
        "mqtt_pass",
        "auth_pass",
        "script_host_key",
    }
