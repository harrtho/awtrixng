"""Tests for ``system.get`` of both clients."""

import inspect
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

import awtrixng
from awtrixng import (
    ApiError,
    AsyncSystemResource,
    AuthenticationError,
    BadRequestError,
    ConnectionFailed,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    SystemConfig,
    SystemResource,
    SystemUpdate,
)
from tests.answers import ESP32_CAPABILITIES, SYSTEM_LINUX, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/system"
_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}
_SECRETS_BY_NAME: dict[str, Any] = {
    "wifi_pass": f"{_MARK}-wifi",
    "mqtt_pass": f"{_MARK}-mqtt",
    "auth_pass": f"{_MARK}-auth",
    "script_host_key": f"{_MARK}-key",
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


def test_the_resources_have_no_other_methods_than_the_four() -> None:
    for cls in (SystemResource, AsyncSystemResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"get", "update", "wifi_scan", "configure_wifi"}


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


async def _update(clock: Driver, update: SystemUpdate) -> SystemConfig:
    return await resolve(clock.client.system.update(update))


def test_update_takes_the_update_by_position_only_and_returns_a_config() -> None:
    for cls in (SystemResource, AsyncSystemResource):
        signature = inspect.signature(cls.update, eval_str=True)
        parameter = signature.parameters["update"]

        assert list(signature.parameters) == ["self", "update"]
        assert parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameter.annotation is SystemUpdate
        assert signature.return_annotation is SystemConfig


def test_the_coroutine_of_update_is_async_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SystemResource.update)
    assert inspect.iscoroutinefunction(AsyncSystemResource.update)


def test_the_docstrings_of_both_clients_are_the_same() -> None:
    assert SystemResource.update.__doc__ == AsyncSystemResource.update.__doc__
    assert SystemResource.update.__doc__ is not None


async def test_an_update_sends_one_put_with_only_the_fields_that_are_set(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    config = await _update(
        clock, SystemUpdate(mqtt_host="broker.invalid", mqtt_port=1883)
    )

    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.content) == {
        "mqttHost": "broker.invalid",
        "mqttPort": 1883,
    }
    assert isinstance(config, SystemConfig)
    assert config.mqtt_port == 8883


async def test_the_secrets_are_sent_as_text_and_the_answer_has_none(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    config = await _update(clock, SystemUpdate(**_SECRETS_BY_NAME))

    (request,) = handler.requests
    assert json.loads(request.content) == _SECRETS
    assert config.wifi_pass is None
    assert config.script_host_key is None
    assert _MARK not in repr(config)


async def test_an_answer_that_echoes_the_secrets_hides_them(connect: Connect) -> None:
    clock = connect(
        _Clock(httpx.Response(200, json={**SYSTEM_LINUX, **_SECRETS})),
    )

    config = await _update(clock, SystemUpdate(hostname="clock"))

    assert _MARK not in repr(config)
    assert _MARK not in config.model_dump_json()


@pytest.mark.parametrize(
    "update", [None, {"hostname": "clock"}, SystemConfig(), "hostname"]
)
async def test_an_update_of_another_type_raises_before_any_request(
    connect: Connect, update: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="update must be a SystemUpdate"):
        await resolve(clock.client.system.update(update))

    assert handler.requests == []


async def test_an_update_that_sets_nothing_raises_before_any_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="update sets nothing"):
        await _update(clock, SystemUpdate())

    assert handler.requests == []


async def test_an_empty_secret_raises_before_any_request_without_its_value(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    update = SystemUpdate.model_construct(wifi_pass=SecretStr(""), hostname=_MARK)

    with pytest.raises(ValueError, match="wifi_pass must not be empty") as caught:
        await _update(clock, update)

    assert handler.requests == []
    assert _MARK not in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "invalidPinConfig", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (500, "internal", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised_for_a_change(
    connect: Connect,
    status: int,
    code: str,
    error: type[ApiError],
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _update(clock, SystemUpdate(hostname="clock"))

    assert caught.value.status == status


async def test_a_422_names_the_field(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(422, "validationFailed")))

    with pytest.raises(InvalidValueError) as caught:
        await _update(clock, SystemUpdate(mqtt_enabled=True))

    assert caught.value.field == "name"


async def test_a_busy_clock_is_asked_again_with_the_same_body(
    connect: Connect,
) -> None:
    bodies: list[bytes] = []
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        return answers.pop(0) if answers else httpx.Response(200, json=SYSTEM_LINUX)

    clock = connect(handler)

    await _update(clock, SystemUpdate(**_SECRETS_BY_NAME))

    assert len(bodies) == 2
    assert bodies[0] == bodies[1]
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"mqttPort": f"{_MARK}-port", **_SECRETS}),
    ],
    ids=["text", "empty", "array", "wrong-type"],
)
async def test_an_answer_of_a_change_that_cannot_be_read_shows_no_value(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _update(clock, SystemUpdate(**_SECRETS_BY_NAME))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def _refuse() -> httpx.Response:
    raise httpx.ConnectError("refused")


class _Switching:
    """A clock that is an ESP32 until it got a change, and then a TC002."""

    def __init__(self, outcome: Callable[[], httpx.Response] | None = None) -> None:
        self.outcome = outcome
        self.capabilities = ESP32_CAPABILITIES
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _PATH:
            self.capabilities = TC002_CAPABILITIES
            if self.outcome is not None:
                return self.outcome()
            return httpx.Response(200, json=SYSTEM_LINUX)
        return httpx.Response(200, json=self.capabilities)


@pytest.mark.parametrize(
    "outcome",
    [
        None,
        lambda: error_answer(422, "validationFailed"),
        lambda: error_answer(500, "internal"),
        lambda: httpx.Response(200, content=b"?"),
        _refuse,
    ],
    ids=["200", "422", "500", "unreadable", "connection"],
)
async def test_the_capabilities_are_dropped_after_the_request_was_sent(
    connect: Connect, outcome: Callable[[], httpx.Response] | None
) -> None:
    handler = _Switching(outcome)
    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())

    try:
        await _update(clock, SystemUpdate(hostname="clock"))
    except (ApiError, InvalidResponseError, ConnectionFailed):
        pass
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()
    assert handler.paths[0] == handler.paths[-1] == "/api/v1/capabilities"
    assert set(handler.paths[1:-1]) == {_PATH}


async def test_the_capabilities_are_kept_when_nothing_was_sent(
    connect: Connect,
) -> None:
    handler = _Switching()
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ValueError, match="update sets nothing"):
        await _update(clock, SystemUpdate())
    await resolve(clock.client.device.capabilities())

    assert handler.paths == ["/api/v1/capabilities"]
