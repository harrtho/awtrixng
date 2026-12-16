"""Tests for ``oauth.set_client`` of both clients."""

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
    InvalidValueError,
    NotFoundError,
    OAuthResource,
    PayloadTooLargeError,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/oauth/script-a"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-3317-os"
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


async def _set(clock: Driver, name: Any = "script-a", **arguments: Any) -> None:
    if not arguments:
        arguments = {"client_id": "id"}
    await resolve(clock.client.oauth.set_client(name, **arguments))


def test_set_client_takes_the_name_and_three_keyword_only_fields() -> None:
    for cls in (OAuthResource, AsyncOAuthResource):
        signature = inspect.signature(cls.set_client, eval_str=True)
        parameters = signature.parameters

        assert list(parameters) == [
            "self",
            "name",
            "client_id",
            "client_secret",
            "clear_secret",
        ]
        assert parameters["name"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        for field in ("client_id", "client_secret", "clear_secret"):
            assert parameters[field].kind is inspect.Parameter.KEYWORD_ONLY
            assert parameters[field].default is None
        assert parameters["client_secret"].annotation == str | SecretStr | None
        assert parameters["clear_secret"].annotation == bool | None
        assert signature.return_annotation is None


def test_set_client_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(OAuthResource.set_client)
    assert inspect.iscoroutinefunction(AsyncOAuthResource.set_client)


def test_the_docstrings_name_the_option_the_keeping_of_an_empty_secret_and_the_id() -> (
    None
):
    for cls in (OAuthResource, AsyncOAuthResource):
        assert cls.set_client.__doc__ is not None
        doc = " ".join(cls.set_client.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "empty secret on the wire means that the saved secret is kept" in doc
        assert "clear_secret=True" in doc
        assert "signs the script out" in doc
        assert "4096 bytes" in doc
        assert "storage failed" in doc
        assert "Nothing here asks for a confirmation" in doc
        assert "Seen on awtrix-linux" in doc
        assert "TC002" in doc


async def test_an_allowed_change_sends_one_post_with_the_marker_the_origin_and_the_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock, client_id="id", client_secret=SecretStr("s"))

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.query == b""
    assert request.headers["X-Awtrix-OAuth"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert request.headers["Content-Type"] == "application/json"
    assert request.content == b'{"clientId":"id","clientSecret":"s"}'
    assert _web_ui_names(request) == {"origin", "x-awtrix-oauth"}


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        ({"client_secret": "s"}, b'{"clientSecret":"s"}'),
        ({"clear_secret": True}, b'{"clearSecret":true}'),
        (
            {"client_id": "id", "clear_secret": True},
            b'{"clientId":"id","clearSecret":true}',
        ),
    ],
)
async def test_only_the_fields_that_are_given_are_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock, **arguments)

    assert handler.sent[0].content == body


async def test_the_capabilities_request_carries_no_web_ui_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock)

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

    await _set(clock)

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
        await _set(clock, client_secret=f"{_MARK}-s")

    assert handler.requests == []
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_an_input_that_is_refused_sends_nothing_with_or_without_the_option(
    connect: Connect,
) -> None:
    handler = _Clock()
    cases: list[dict[str, Any]] = [
        {},
        {"client_secret": ""},
        {"clear_secret": False},
        {"client_secret": "s", "clear_secret": True},
        {"client_id": 5},
        {"client_id": "\ud800"},
        {"client_id": "a" * 4097},
    ]

    for options in ({}, _OPTION):
        clock = connect(handler, **options)
        for case in cases:
            with pytest.raises(ValueError):
                await resolve(clock.client.oauth.set_client("script-a", **case))

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_post(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_OAUTH)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _set(clock, client_secret=f"{_MARK}-s")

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
        await _set(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_capabilities_stay_cached_after_a_change(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock)
    await _set(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_body_above_8192_bytes_is_refused_before_it_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _set(
            clock,
            client_id="a" * 4096,
            client_secret=f"{_MARK}-" + "b" * (4096 - len(_MARK) - 1),
        )

    # Only the capabilities were read, and no request had the web UI headers.
    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert "8192" in str(caught.value)
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_a_body_of_exactly_8192_bytes_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    # {"clientId":"...","clientSecret":"..."} has 33 bytes besides the two texts.
    await _set(clock, client_id="a" * 4096, client_secret="b" * (8192 - 33 - 4096))

    (request,) = handler.sent
    assert len(request.content) == 8192


async def test_a_busy_clock_is_asked_again_with_the_same_headers_and_body(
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

    await _set(clock, client_id="id", client_secret="s")

    first, second = seen
    assert first.content == second.content == b'{"clientId":"id","clientSecret":"s"}'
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
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised_without_the_secret(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _set(clock, client_secret=f"{_MARK}-s")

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
        await _set(clock)


async def test_the_secret_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock(error_answer(500, "internalError"))
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    with pytest.raises(ApiError) as caught:
        await _set(
            clock,
            client_id=f"{_MARK}-i",
            client_secret=SecretStr(f"{_MARK}-s"),
        )

    assert caplog.records
    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert f"{_MARK}-s" in handler.sent[0].content.decode()


async def test_a_logged_change_holds_no_client_id_or_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    await _set(clock, client_id=f"{_MARK}-i", client_secret=f"{_MARK}-s")

    assert caplog.records
    assert _MARK not in caplog.text
