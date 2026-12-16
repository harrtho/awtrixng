"""Tests for ``oauth.sign_out`` of both clients."""

import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncOAuthResource,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    OAuthResource,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/oauth/script-a"
_CAPABILITIES = "/api/v1/capabilities"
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
        return ok_answer()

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


async def _sign_out(clock: Driver, name: Any = "script-a") -> None:
    await resolve(clock.client.oauth.sign_out(name))


def test_sign_out_takes_the_name_and_returns_nothing() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.sign_out, eval_str=True)

        assert list(signature.parameters) == ["self", "name"]
        assert signature.parameters["name"].annotation is str
        assert signature.return_annotation is None


def test_sign_out_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.sign_out)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.sign_out)


def test_the_docstrings_name_the_option_the_description_and_the_missing_gate() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        assert cls.sign_out.__doc__ is not None
        doc = " ".join(cls.sign_out.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "Nothing here asks for a confirmation" in doc
        assert "Seen on awtrix-linux" in doc
        assert "TC002" in doc


async def test_an_allowed_sign_out_sends_one_delete_with_the_marker_and_the_origin(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _sign_out(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "DELETE"
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert request.headers["X-Awtrix-OAuth"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert _web_ui_names(request) == {"origin", "x-awtrix-oauth"}


async def test_only_the_route_that_changes_carries_the_headers(
    connect: Connect,
) -> None:
    seen: list[httpx.Request] = []
    status = {
        "name": "script-a",
        "provider": "accounts.example.invalid",
        "scope": "read",
        "pkce": True,
        "clientId": "",
        "clientSecretSet": False,
        "state": "signedOut",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        if request.method == "DELETE":
            return ok_answer()
        if request.url.path == _PATH:
            return httpx.Response(200, json=status)
        return httpx.Response(200, json={"redirectUri": "x", "apps": [status]})

    clock = connect(handler, **_OPTION)

    await _sign_out(clock)
    await resolve(clock.client.oauth.get("script-a"))
    await resolve(clock.client.oauth.list())

    assert [request.url.path for request in seen] == [
        _CAPABILITIES,
        _PATH,
        _PATH,
        "/api/v1/oauth",
    ]
    assert [_web_ui_names(request) for request in seen] == [
        set(),
        {"origin", "x-awtrix-oauth"},
        set(),
        set(),
    ]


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

    await _sign_out(clock)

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
        await _sign_out(clock)

    assert handler.requests == []


async def test_a_name_that_is_refused_sends_nothing_with_or_without_the_option(
    connect: Connect,
) -> None:
    handler = _Clock()

    for options in ({}, _OPTION):
        clock = connect(handler, **options)
        with pytest.raises(ValueError, match="name"):
            await _sign_out(clock, "a/b")

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_delete(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_OAUTH)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _sign_out(clock)

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "the script sign-ins"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _sign_out(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_capabilities_stay_cached_after_a_sign_out(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _sign_out(clock)
    await _sign_out(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_busy_clock_is_asked_again_with_the_same_headers(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        seen.append(request)
        return answers.pop(0) if answers else ok_answer()

    clock = connect(handler, **_OPTION)

    await _sign_out(clock)

    first, second = seen
    assert first.method == second.method == "DELETE"
    assert first.headers["X-Awtrix-OAuth"] == second.headers["X-Awtrix-OAuth"] == "1"
    assert first.headers["Origin"] == second.headers["Origin"]
    assert len(second.headers.get_list("Origin")) == 1
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _sign_out(clock)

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
        await _sign_out(clock)


async def test_an_answer_without_ok_is_an_invalid_response(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": False})), **_OPTION)

    with pytest.raises(InvalidResponseError):
        await _sign_out(clock)
