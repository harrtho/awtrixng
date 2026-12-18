"""Tests for the methods of ``secrets`` of both clients."""

import inspect
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncSecretsResource,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    SecretsResource,
    SecretStatus,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/secrets"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-5513-sk"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_LISTED: dict[str, Any] = {"apps": ["script-b", "script-a"]}
_KEYS: dict[str, Any] = {
    "keys": [
        {
            "key": "api_key",
            "label": "API key",
            "help": "",
            "set": True,
            "hosts": ["api.example.invalid"],
        }
    ]
}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = TC002_CAPABILITIES,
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
        return httpx.Response(200, json=_LISTED)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _list(clock: Driver) -> list[str]:
    return await resolve(clock.client.secrets.list())


@pytest.mark.parametrize("name", ["SecretsResource", "AsyncSecretsResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_list_takes_no_argument_and_returns_the_names() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        signature = inspect.signature(cls.list, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation == list[str]


def test_list_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SecretsResource.list)
    assert inspect.iscoroutinefunction(AsyncSecretsResource.list)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        doc = cls.list.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = (
        SecretsResource if isinstance(clock, SyncDriver) else AsyncSecretsResource
    )
    assert type(clock.client.secrets) is expected


async def test_a_list_sends_one_get_without_a_query_a_body_or_a_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    names = await _list(clock)

    assert names == ["script-b", "script-a"]
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_a_client_that_may_send_web_ui_headers_sends_none_for_a_list(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=True)

    await _list(clock)

    for request in handler.requests:
        assert "origin" not in request.headers
        assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_the_capabilities_are_read_once_and_then_the_answer(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _list(clock)
    await _list(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [
        ({**LINUX_CAPABILITIES, "secret": False}, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
        ({**TC002_CAPABILITIES, "secret": False}, "tc002"),
    ],
)
async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _list(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the API keys"
    assert caught.value.platform == platform


@pytest.mark.parametrize("platform", ["tc002", "linux"])
async def test_tc002_and_linux_with_the_flag_are_let_through(
    connect: Connect, platform: str
) -> None:
    handler = _Clock(
        capabilities={
            **LINUX_CAPABILITIES,
            "secret": True,
            "platform": {"id": platform},
        }
    )
    clock = connect(handler)

    await _list(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_404_with_the_flag_is_a_not_found_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _list(clock)


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [TC002_CAPABILITIES, {**TC002_CAPABILITIES, "secret": False}]
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _list(clock)

    assert paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return answers.pop(0) if answers else httpx.Response(200, json=_LISTED)

    clock = connect(handler)

    assert await _list(clock) == ["script-b", "script-a"]
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _list(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _list(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={}),
        lambda: httpx.Response(200, json={"apps": [1]}),
        lambda: httpx.Response(200, json={"apps": [_MARK, {"name": _MARK}]}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "int", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _list(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


# The keys of one script.


async def _get(clock: Driver, name: Any = "script-a") -> SecretStatus:
    return await resolve(clock.client.secrets.get(name))


def test_get_takes_the_name_and_returns_the_status() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        signature = inspect.signature(cls.get, eval_str=True)

        assert list(signature.parameters) == ["self", "name"]
        assert signature.parameters["name"].annotation is str
        assert signature.return_annotation is SecretStatus


def test_get_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SecretsResource.get)
    assert inspect.iscoroutinefunction(AsyncSecretsResource.get)


def test_the_docstrings_of_get_separate_what_was_seen_from_the_description() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        assert cls.get.__doc__ is not None
        doc = " ".join(cls.get.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "no @secret line" in doc
        assert "never returned" in doc
        assert "TC002" in doc


async def test_the_keys_of_one_script_are_one_get_to_the_path_of_the_script(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=_KEYS))
    clock = connect(handler)

    status = await _get(clock, "script-a")

    assert isinstance(status, SecretStatus)
    assert status.keys[0].is_set is True
    assert handler.paths == [_CAPABILITIES, f"{_PATH}/script-a"]
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_the_reason_of_a_line_that_cannot_be_used_is_read(
    connect: Connect,
) -> None:
    body = {"invalid": "@secret: bad key"}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    status = await _get(clock)

    assert status.invalid == "@secret: bad key"
    assert status.keys == []


@pytest.mark.parametrize(
    "name",
    ["", "a b", "a/b", "..", "a.b", "ä", "a" * 33, "active", "order", _MARK, None, 5],
)
async def test_a_name_that_is_refused_sends_nothing(
    connect: Connect, name: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name") as caught:
        await _get(clock, name if name != _MARK else f"{_MARK}/x")

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert handler.requests == []


async def test_a_clock_without_the_flag_is_refused_before_the_request_of_one(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities={**LINUX_CAPABILITIES, "secret": False})
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _get(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the API keys"


@pytest.mark.parametrize("message", ["no @secret line", "unknown route"])
async def test_both_404_answers_are_not_found_errors_and_read_the_capabilities_again(
    connect: Connect, message: str
) -> None:
    body = {"error": {"code": "notFound", "message": message}}
    handler = _Clock(httpx.Response(404, json=body))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _get(clock)

    assert caught.value.code == "notFound"
    assert handler.paths == [_CAPABILITIES, f"{_PATH}/script-a", _CAPABILITIES]


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature_for_one(
    connect: Connect,
) -> None:
    capabilities = [TC002_CAPABILITIES, {**TC002_CAPABILITIES, "secret": False}]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _get(clock)


async def test_a_busy_clock_is_asked_again_for_the_keys_of_one_script(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return answers.pop(0) if answers else httpx.Response(200, json=_KEYS)

    clock = connect(handler)

    assert (await _get(clock)).keys[0].key == "api_key"
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [(401, "unauthorized", AuthenticationError), (500, "internalError", ApiError)],
)
async def test_the_other_errors_of_the_clock_are_raised_for_one_script(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _get(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        {"keys": [{"key": _MARK, "set": _MARK}]},
        {"keys": _MARK},
        {"other": _MARK},
    ],
)
async def test_an_answer_that_is_no_status_is_an_invalid_response_for_one_script(
    connect: Connect, answer: dict[str, Any]
) -> None:
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    with pytest.raises(InvalidResponseError) as caught:
        await _get(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_the_keys_of_one_script_log_no_unknown_value(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"keys": _KEYS["keys"], "apiValue": _MARK}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    with caplog.at_level(logging.DEBUG):
        status = await _get(clock)

    assert status.model_extra is not None
    assert status.model_extra["apiValue"].get_secret_value() == _MARK
    assert _MARK not in caplog.text
    assert _MARK not in repr(status)
