"""Tests for ``oauth.finish`` of both clients."""

import inspect
import logging
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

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

_PATH = "/api/v1/oauth/script-a/code"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-3317-os"
_NO_OAUTH = {**TC002_CAPABILITIES, "oauth": False}
_OPTION: dict[str, Any] = {"allow_web_ui_routes": True}


def _accepted() -> httpx.Response:
    return httpx.Response(202, json={"ok": True})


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
        return _accepted()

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


async def _finish(clock: Driver, name: Any = "script-a", **arguments: Any) -> None:
    values = {"code": "the-code", "state": "the-state", **arguments}
    await resolve(clock.client.oauth.finish(name, **values))


def test_finish_takes_the_name_and_the_code_and_the_state_as_keywords() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.finish, eval_str=True)
        parameters = signature.parameters

        assert list(parameters) == ["self", "name", "code", "state"]
        assert parameters["name"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        for field in ("code", "state"):
            assert parameters[field].kind is inspect.Parameter.KEYWORD_ONLY
            assert parameters[field].default is inspect.Parameter.empty
            assert parameters[field].annotation == str | SecretStr
        assert signature.return_annotation is None


def test_finish_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.finish)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.finish)


def test_the_docstrings_warn_about_the_secrets_and_the_exchange_that_follows() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        assert cls.finish.__doc__ is not None
        doc = " ".join(cls.finish.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "WARNING" in doc
        assert "secrets" in doc
        assert "202" in doc
        assert "get(name).state" in doc
        assert "sign-in expired or unknown" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "Nothing here asks for a confirmation" in doc
        assert "Seen on awtrix-linux" in doc
        assert "A real code was never sent" in doc
        assert "TC002" in doc


async def test_an_allowed_finish_sends_one_post_with_the_marker_the_origin_and_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await resolve(clock.client.oauth.finish("script-a", code="c", state="s"))

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.query == b""
    assert request.content == b'{"code":"c","state":"s"}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["X-Awtrix-OAuth"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert _web_ui_names(request) == {"origin", "x-awtrix-oauth"}


async def test_a_secret_str_is_accepted(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _finish(clock, code=SecretStr("c1"), state=SecretStr("s1"))

    assert handler.sent[0].content == b'{"code":"c1","state":"s1"}'


async def test_the_capabilities_request_carries_no_web_ui_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _finish(clock)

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

    await _finish(clock)

    (request,) = handler.sent
    assert request.headers["Origin"] == origin
    assert request.headers["Origin"] == "http://" + request.headers["Host"]


@pytest.mark.parametrize("options", [{}, {"allow_web_ui_routes": False}])
async def test_a_client_without_the_option_sends_nothing_and_reads_no_capabilities(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler, **options)

    with pytest.raises(WebUiRoutesDisabledError) as caught:
        await _finish(clock, code=f"{_MARK}-c", state=f"{_MARK}-s")

    assert handler.requests == []
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_an_input_that_is_refused_sends_nothing_with_or_without_the_option(
    connect: Connect,
) -> None:
    handler = _Clock()
    cases: list[dict[str, Any]] = [
        {"code": ""},
        {"state": ""},
        {"code": 5},
        {"state": None},
        {"code": "\ud800"},
        {"code": "a" * 4097},
        {"state": "**********"},
    ]

    for options in ({}, _OPTION):
        clock = connect(handler, **options)
        for case in cases:
            with pytest.raises(ValueError):
                await _finish(clock, **case)

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_post(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_OAUTH)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _finish(clock, code=f"{_MARK}-c")

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "the script sign-ins"
    assert _MARK not in str(caught.value)


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _finish(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_a_200_is_an_api_error_and_not_a_success(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json={"ok": True}))
    clock = connect(handler, **_OPTION)

    with pytest.raises(ApiError) as caught:
        await _finish(clock)

    assert type(caught.value) is ApiError
    assert caught.value.status == 200


async def test_a_202_without_ok_is_an_invalid_response(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(202, json={"ok": False})), **_OPTION)

    with pytest.raises(InvalidResponseError):
        await _finish(clock)


async def test_nothing_waits_for_the_exchange(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _finish(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_with_the_same_headers_and_body(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        seen.append(request)
        return answers.pop(0) if answers else _accepted()

    clock = connect(handler, **_OPTION)

    await _finish(clock)

    first, second = seen
    assert first.content == second.content == b'{"code":"the-code","state":"the-state"}'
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
        (422, "validationFailed", "sign-in expired or unknown", InvalidValueError),
        (422, "validationFailed", "invalid code", InvalidValueError),
        (500, "internalError", "reason", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised_without_the_code_and_the_state(
    connect: Connect, status: int, code: str, message: str, error: type[ApiError]
) -> None:
    body = {"error": {"code": code, "message": message}}
    handler = _Clock(httpx.Response(status, json=body))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _finish(clock, code=f"{_MARK}-c", state=f"{_MARK}-s")

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.sent) == 1
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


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
        await _finish(clock)


async def test_the_code_and_the_state_are_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock(error_answer(500, "internalError"))
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    with pytest.raises(ApiError) as caught:
        await _finish(
            clock, code=SecretStr(f"{_MARK}-c"), state=SecretStr(f"{_MARK}-s")
        )

    assert caplog.records
    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert f"{_MARK}-c" in handler.sent[0].content.decode()
    assert f"{_MARK}-s" in handler.sent[0].content.decode()


async def test_a_logged_finish_holds_neither_value(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    await _finish(clock, code=f"{_MARK}-c", state=f"{_MARK}-s")

    assert caplog.records
    assert _MARK not in caplog.text
