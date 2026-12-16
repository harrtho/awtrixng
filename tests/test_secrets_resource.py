"""Tests for the methods of ``secrets`` of both clients."""

import inspect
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


async def test_the_flag_decides_and_the_platform_does_not(connect: Connect) -> None:
    handler = _Clock(capabilities={**ESP32_CAPABILITIES, "secret": True})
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
