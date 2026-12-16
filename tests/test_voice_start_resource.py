"""Tests for ``voice.start`` of both clients."""

import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncVoiceResource,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    UnsupportedFeatureError,
    VoiceResource,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/voice/start"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-6613-wk"
_VOICE = {**TC002_CAPABILITIES, "voice": True}
_NO_VOICE = {**TC002_CAPABILITIES, "voice": False}
_OPTION: dict[str, Any] = {"allow_web_ui_routes": True}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = _VOICE,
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


async def _start(clock: Driver) -> None:
    await resolve(clock.client.voice.start())


def test_start_takes_no_argument_and_returns_nothing() -> None:
    for cls in (VoiceResource, AsyncVoiceResource):
        signature = inspect.signature(cls.start, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is None


def test_start_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(VoiceResource.start)
    assert inspect.iscoroutinefunction(AsyncVoiceResource.start)


def test_the_docstrings_name_the_option_the_effects_and_the_upstream_description() -> (
    None
):
    for cls in (VoiceResource, AsyncVoiceResource):
        doc = cls.start.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "voiceUnavailable" in doc
        assert "microphone" in doc
        assert "TC002" in doc


async def test_an_allowed_start_sends_one_post_without_a_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _start(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert request.headers["X-Awtrix-Voice"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert _web_ui_names(request) == {"origin", "x-awtrix-voice"}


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
        ("[::1]", 8080, "http://[::1]:8080"),
        ("clock.invalid", None, "http://clock.invalid"),
    ],
)
async def test_the_origin_names_the_clock_with_its_port(
    connect: Connect, host: str, port: int | None, origin: str
) -> None:
    handler = _Clock()
    clock = connect(handler, host, port=port, **_OPTION)

    await _start(clock)

    assert handler.sent[0].headers["Origin"] == origin


@pytest.mark.parametrize("options", [{}, {"allow_web_ui_routes": False}])
async def test_a_client_without_the_option_sends_nothing_and_reads_no_capabilities(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler, **options)

    with pytest.raises(WebUiRoutesDisabledError):
        await _start(clock)

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_post(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_VOICE)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _start(clock)

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "starting the voice assistant"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _start(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_a_busy_clock_is_asked_again_with_the_same_headers(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_VOICE)
        seen.append(request)
        return answers.pop(0) if answers else ok_answer()

    clock = connect(handler, **_OPTION)

    await _start(clock)

    first, second = seen
    assert first.headers["X-Awtrix-Voice"] == second.headers["X-Awtrix-Voice"] == "1"
    assert first.headers["Origin"] == second.headers["Origin"]
    assert len(second.headers.get_list("Origin")) == 1
    assert first.content == second.content == b""
    assert len(clock.sleeps) == 1


async def test_a_409_is_a_conflict_with_its_code_and_is_not_asked_again(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(409, "voiceUnavailable"))
    clock = connect(handler, **_OPTION)

    with pytest.raises(ConflictError) as caught:
        await _start(clock)

    assert type(caught.value) is ConflictError
    assert caught.value.code == "voiceUnavailable"
    assert len(handler.sent) == 1
    assert clock.sleeps == []


async def test_a_405_is_an_api_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(405, "methodNotAllowed")), **_OPTION)

    with pytest.raises(ApiError) as caught:
        await _start(clock)

    assert caught.value.status == 405
    assert type(caught.value) is ApiError


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_other_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _start(clock)

    assert type(caught.value) is error
    assert len(handler.sent) == 1


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [_VOICE, _NO_VOICE]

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
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, json={}),
        lambda: httpx.Response(200, json={"ok": False}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty-object", "not-ok", "html"],
)
async def test_an_answer_that_is_not_ok_is_an_invalid_response(
    connect: Connect, answer: Any
) -> None:
    clock = connect(_Clock(answer()), **_OPTION)

    with pytest.raises(InvalidResponseError) as caught:
        await _start(clock)

    assert _MARK not in str(caught.value)
