"""Tests for the methods of ``voice`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncVoiceResource,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
    UnsupportedFeatureError,
    VoiceConfig,
    VoiceResource,
    VoiceState,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/voice"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-6613-wk"
# What the upstream description says a clock with the flag voice reports.
_VOICE = {**LINUX_CAPABILITIES, "voice": True}
_NO_VOICE = {**LINUX_CAPABILITIES, "voice": False}
_STATE: dict[str, Any] = {
    "config": {
        "enabled": False,
        "wakeWord": True,
        "wakeSensitivity": "high",
        "wakeCutoff": 0.6,
        "assistant": "off",
        "url": "",
        "pipeline": "",
        "device": "",
        "tokenSet": False,
    },
    "state": "offline",
    "error": "",
    "lastError": "timeout",
    "wakeWordAvailable": True,
    "wakeListening": False,
    "assistantApps": ["one", "two"],
    "pipelines": [{"id": "p1", "name": "Home"}],
}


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
        return httpx.Response(200, json=_STATE)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _state(clock: Driver) -> VoiceState:
    return await resolve(clock.client.voice.state())


@pytest.mark.parametrize(
    "name",
    ["VoiceResource", "AsyncVoiceResource", "VoiceState", "VoiceConfig"],
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_the_documented_methods() -> None:
    for cls in (VoiceResource, AsyncVoiceResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"state", "update", "start"}


def test_state_takes_no_argument_and_returns_the_state() -> None:
    for cls in (VoiceResource, AsyncVoiceResource):
        signature = inspect.signature(cls.state, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is VoiceState


def test_state_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(VoiceResource.state)
    assert inspect.iscoroutinefunction(AsyncVoiceResource.state)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (VoiceResource, AsyncVoiceResource):
        doc = cls.state.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = VoiceResource if isinstance(clock, SyncDriver) else AsyncVoiceResource
    assert type(clock.client.voice) is expected


async def test_a_read_sends_one_get_without_a_query_a_body_or_a_web_ui_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    state = await _state(clock)

    assert isinstance(state, VoiceState)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_the_state_is_read_from_the_answer(connect: Connect) -> None:
    clock = connect(_Clock())

    state = await _state(clock)

    assert isinstance(state.config, VoiceConfig)
    assert state.config.wake_cutoff == 0.6
    assert state.config.wake_sensitivity == "high"
    assert state.config.token_set is False
    assert state.state == "offline"
    assert state.last_error == "timeout"
    assert state.assistant_apps == ["one", "two"]
    assert state.pipelines == [{"id": "p1", "name": "Home"}]


async def test_a_read_needs_no_allow_web_ui_routes(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=False)

    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_capabilities_are_read_once_and_then_the_state(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _state(clock)
    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_VOICE)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the voice assistant state"
    assert caught.value.platform == "linux"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_flag_decides_and_no_platform_is_named(connect: Connect) -> None:
    handler = _Clock(capabilities={**TC002_CAPABILITIES, "voice": True})
    clock = connect(handler)

    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_flag_of_another_platform_is_taken_as_well(connect: Connect) -> None:
    capabilities = {**TC002_CAPABILITIES, "platform": {"id": "esp32"}, "voice": True}
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [_VOICE, _NO_VOICE]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _state(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_VOICE)
        return answers.pop(0) if answers else httpx.Response(200, json=_STATE)

    clock = connect(handler)

    assert (await _state(clock)).state == "offline"
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _state(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _state(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"state": "ready"}),
        lambda: httpx.Response(200, json={**_STATE, "state": [_MARK]}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _state(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
