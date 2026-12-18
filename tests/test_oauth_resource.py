"""Tests for the methods of ``oauth`` of both clients."""

import inspect
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncOAuthResource,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    OAuthList,
    OAuthResource,
    OAuthStatus,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/oauth"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-3317-os"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_APP: dict[str, Any] = {
    "name": "script-a",
    "provider": "accounts.example.invalid",
    "scope": "read",
    "pkce": True,
    "clientId": "client-id",
    "clientSecretSet": True,
    "state": "signedIn",
}
_LISTED: dict[str, Any] = {
    "redirectUri": "https://redirect.example.invalid/callback",
    "apps": [_APP],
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


async def _list(clock: Driver) -> OAuthList:
    return await resolve(clock.client.oauth.list())


@pytest.mark.parametrize("name", ["OAuthResource", "AsyncOAuthResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_list_is_documented_and_takes_no_argument() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.list, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is OAuthList


def test_list_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.list)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.list)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        doc = cls.list.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = OAuthResource if isinstance(clock, SyncDriver) else AsyncOAuthResource
    assert type(clock.client.oauth) is expected


async def test_a_list_sends_one_get_without_a_query_a_body_or_a_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    listed = await _list(clock)

    assert isinstance(listed, OAuthList)
    assert listed.apps[0].name == "script-a"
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
        (LINUX_CAPABILITIES, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
        ({**TC002_CAPABILITIES, "oauth": False}, "tc002"),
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
    assert caught.value.feature == "the script sign-ins"
    assert caught.value.platform == platform


@pytest.mark.parametrize("platform", ["tc002", "linux"])
async def test_tc002_and_linux_with_the_flag_are_let_through(
    connect: Connect, platform: str
) -> None:
    handler = _Clock(
        capabilities={
            **LINUX_CAPABILITIES,
            "oauth": True,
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
    capabilities = [TC002_CAPABILITIES, {**TC002_CAPABILITIES, "oauth": False}]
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

    assert (await _list(clock)).apps[0].name == "script-a"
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
        lambda: httpx.Response(200, json={"redirectUri": "x", "apps": [{"pkce": 1}]}),
        lambda: httpx.Response(
            200,
            json={"redirectUri": "x", "apps": [{**_APP, "pkce": _MARK}]},
        ),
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


async def test_a_list_logs_no_client_id(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {**_LISTED, "apps": [{**_APP, "clientId": _MARK}]}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    with caplog.at_level(logging.DEBUG):
        listed = await _list(clock)

    assert listed.apps[0].client_id == _MARK
    assert _MARK not in caplog.text
    assert _MARK not in repr(listed)


# The sign-in of one script.


async def _get(clock: Driver, name: Any = "script-a") -> OAuthStatus:
    return await resolve(clock.client.oauth.get(name))


def test_get_takes_the_name_and_returns_the_status() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.get, eval_str=True)

        assert list(signature.parameters) == ["self", "name"]
        assert signature.parameters["name"].annotation is str
        assert signature.return_annotation is OAuthStatus


def test_get_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.get)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.get)


def test_the_docstrings_of_get_separate_what_was_seen_from_the_description() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        doc = cls.get.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "no @oauth line" in doc
        assert "TC002" in doc


async def test_one_sign_in_sends_one_get_to_the_path_of_the_script(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=_APP))
    clock = connect(handler)

    status = await _get(clock, "script-a")

    assert isinstance(status, OAuthStatus)
    assert status.state == "signedIn"
    assert handler.paths == [_CAPABILITIES, f"{_PATH}/script-a"]
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_a_status_with_an_error_is_read(connect: Connect) -> None:
    body = {**_APP, "state": "error", "error": "no connection"}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    status = await _get(clock)

    assert status.state == "error"
    assert status.error == "no connection"
    assert status.invalid is None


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
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _get(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the script sign-ins"


@pytest.mark.parametrize("message", ["no @oauth line", "unknown route"])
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
    capabilities = [TC002_CAPABILITIES, {**TC002_CAPABILITIES, "oauth": False}]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _get(clock)


async def test_a_busy_clock_is_asked_again_for_one_sign_in(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return answers.pop(0) if answers else httpx.Response(200, json=_APP)

    clock = connect(handler)

    assert (await _get(clock)).name == "script-a"
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [(401, "unauthorized", AuthenticationError), (500, "internalError", ApiError)],
)
async def test_the_other_errors_of_the_clock_are_raised_for_one_sign_in(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _get(clock)

    assert caught.value.status == status


async def test_an_answer_that_is_no_status_is_an_invalid_response_without_values(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={**_APP, "pkce": _MARK})))

    with pytest.raises(InvalidResponseError) as caught:
        await _get(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_one_sign_in_logs_no_client_id(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={**_APP, "clientId": _MARK})))

    with caplog.at_level(logging.DEBUG):
        status = await _get(clock)

    assert status.client_id == _MARK
    assert _MARK not in caplog.text
    assert _MARK not in repr(status)
