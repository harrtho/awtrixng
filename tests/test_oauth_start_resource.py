"""Tests for ``oauth.start`` of both clients."""

import inspect
import logging
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncOAuthResource,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    OAuthResource,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve

_PATH = "/api/v1/oauth/script-a/start"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-3317-os"
_URL = f"https://accounts.example.invalid/authorize?client_id={_MARK}&state={_MARK}"
_NO_OAUTH = {**TC002_CAPABILITIES, "oauth": False}
_OPTION: dict[str, Any] = {"allow_web_ui_routes": True}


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
        return httpx.Response(200, json={"url": _URL})

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


def _web_ui_names(request: httpx.Request) -> set[str]:
    return {
        name.lower()
        for name in request.headers
        if name.lower() == "origin" or name.lower().startswith("x-awtrix-")
    }


async def _start(clock: Driver, name: Any = "script-a") -> str:
    return await resolve(clock.client.oauth.start(name))


def test_start_takes_the_name_and_returns_the_address() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.start, eval_str=True)

        assert list(signature.parameters) == ["self", "name"]
        assert signature.parameters["name"].annotation is str
        assert signature.return_annotation is str


def test_start_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.start)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.start)


def test_the_docstrings_warn_that_the_address_is_a_secret() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        assert cls.start.__doc__ is not None
        doc = " ".join(cls.start.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "WARNING" in doc
        assert "secret" in doc
        assert "10 minutes" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "client id missing" in doc
        assert "client secret missing" in doc
        assert "Nothing here asks for a confirmation" in doc
        assert "Seen on awtrix-linux" in doc
        assert "TC002" in doc


async def test_an_allowed_start_sends_one_post_and_returns_the_address(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    assert await _start(clock) == _URL

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.query == b""
    assert request.content == b"{}"
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["X-Awtrix-OAuth"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert _web_ui_names(request) == {"origin", "x-awtrix-oauth"}


async def test_the_capabilities_request_carries_no_web_ui_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _start(clock)

    assert handler.requests[0].url.path == _CAPABILITIES
    assert _web_ui_names(handler.requests[0]) == set()


@pytest.mark.parametrize(
    ("host", "port", "origin"),
    [
        ("clock.invalid", 8080, "http://clock.invalid:8080"),
        ("clock.invalid:81", None, "http://clock.invalid:81"),
        ("[::1]", 8080, "http://[::1]:8080"),
        ("[::1]:8080", None, "http://[::1]:8080"),
        ("clock.invalid", None, "http://clock.invalid"),
    ],
)
async def test_the_origin_names_the_clock_with_its_port(
    connect: Connect, host: str, port: int | None, origin: str
) -> None:
    handler = _Clock()
    clock = connect(handler, host, port=port, **_OPTION)

    await _start(clock)

    (request,) = handler.sent
    assert request.headers["Origin"] == origin
    assert request.headers["Origin"] == "http://" + request.headers["Host"]


@pytest.mark.parametrize("options", [{}, {"allow_web_ui_routes": False}])
async def test_a_client_without_the_option_sends_nothing_and_reads_no_capabilities(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler, **options)

    with pytest.raises(WebUiRoutesDisabledError):
        await _start(clock)

    assert handler.requests == []


async def test_a_name_that_is_refused_sends_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    with pytest.raises(ValueError, match="name"):
        await _start(clock, "a/b")

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_post(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_OAUTH)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _start(clock)

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "the script sign-ins"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _start(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_a_busy_clock_is_asked_again_with_the_same_headers_and_body(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        seen.append(request)
        return answers.pop(0) if answers else httpx.Response(200, json={"url": _URL})

    clock = connect(handler, **_OPTION)

    assert await _start(clock) == _URL

    first, second = seen
    assert first.content == second.content == b"{}"
    assert first.headers["X-Awtrix-OAuth"] == second.headers["X-Awtrix-OAuth"] == "1"
    assert first.headers["Origin"] == second.headers["Origin"]
    assert len(second.headers.get_list("Origin")) == 1
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @oauth line", NotFoundError),
        (422, "validationFailed", "client id missing", InvalidValueError),
        (422, "validationFailed", "client secret missing", InvalidValueError),
        (500, "internalError", "reason", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, message: str, error: type[ApiError]
) -> None:
    body = {"error": {"code": code, "message": message}}
    handler = _Clock(httpx.Response(status, json=body))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _start(clock)

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.sent) == 1


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [TC002_CAPABILITIES, _NO_OAUTH]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _start(clock)


@pytest.mark.parametrize(
    "answer",
    [
        {"url": f"http://accounts.example.invalid/{_MARK}"},
        {"url": f"https:///{_MARK}"},
        {"url": 5, "x": _MARK},
        {"x": _MARK},
        [_MARK],
    ],
)
async def test_an_answer_without_an_https_address_is_an_invalid_response(
    connect: Connect, answer: object
) -> None:
    clock = connect(_Clock(httpx.Response(200, json=answer)), **_OPTION)

    with pytest.raises(InvalidResponseError) as caught:
        await _start(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


async def test_the_address_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    address = await _start(clock)

    assert address == _URL
    assert caplog.records
    assert _MARK not in caplog.text


async def test_the_address_is_not_in_the_error_of_an_answer_that_follows(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    answers = [httpx.Response(200, json={"url": _URL})]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return answers.pop(0) if answers else error_answer(500, "internalError")

    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    await _start(clock)
    with pytest.raises(ApiError) as caught:
        await _start(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in caplog.text
