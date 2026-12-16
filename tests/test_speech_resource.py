"""Tests for the methods of ``speech`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncSpeechResource,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    SpeechResource,
    SpeechVoice,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/speech/voice"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-3518-sr"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_VOICE: dict[str, Any] = {
    "name": "example",
    "language": "en",
    "version": "",
    "bytes": 1000,
    "uploaded": False,
    "maxBytes": 2000000,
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
        return httpx.Response(200, json=_VOICE)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _voice(clock: Driver) -> SpeechVoice:
    return await resolve(clock.client.speech.voice())


async def _delete(clock: Driver) -> SpeechVoice:
    return await resolve(clock.client.speech.delete_voice())


@pytest.mark.parametrize("name", ["SpeechResource", "AsyncSpeechResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_the_documented_methods() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"voice", "upload_voice", "delete_voice"}


def test_voice_takes_no_argument_and_returns_the_voice() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        signature = inspect.signature(cls.voice, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is SpeechVoice


def test_voice_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SpeechResource.voice)
    assert inspect.iscoroutinefunction(AsyncSpeechResource.voice)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        doc = cls.voice.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = SpeechResource if isinstance(clock, SyncDriver) else AsyncSpeechResource
    assert type(clock.client.speech) is expected


async def test_a_read_sends_one_get_without_a_query_a_body_or_a_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    voice = await _voice(clock)

    assert isinstance(voice, SpeechVoice)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_the_voice_is_read_from_the_answer(connect: Connect) -> None:
    clock = connect(_Clock())

    voice = await _voice(clock)

    assert voice.name == "example"
    assert voice.language == "en"
    assert voice.version == ""
    assert voice.size_bytes == 1000
    assert voice.uploaded is False
    assert voice.max_bytes == 2000000


async def test_a_voice_that_is_not_there_is_read_with_the_limit_only(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"name": None, "maxBytes": 5})))

    voice = await _voice(clock)

    assert voice.name is None
    assert voice.max_bytes == 5
    assert voice.model_fields_set == {"name", "max_bytes"}


async def test_the_capabilities_are_read_once_and_then_the_voice(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _voice(clock)
    await _voice(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [
        (LINUX_CAPABILITIES, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
    ],
)
async def test_a_clock_of_another_known_platform_is_refused_before_the_request(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _voice(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "a speech voice"
    assert caught.value.platform == platform


async def test_a_clock_of_a_platform_that_is_not_known_is_asked(
    connect: Connect,
) -> None:
    capabilities = {**TC002_CAPABILITIES, "platform": {"id": "newplatform"}}
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _voice(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_404_on_a_tc002_is_a_not_found_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _voice(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return answers.pop(0) if answers else httpx.Response(200, json=_VOICE)

    clock = connect(handler)

    assert (await _voice(clock)).name == "example"
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _voice(clock)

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
        await _voice(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"name": "x"}),
        lambda: httpx.Response(200, json={**_VOICE, "name": [_MARK]}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _voice(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


# The removal.

_BUILT_IN: dict[str, Any] = {**_VOICE, "name": "built-in", "uploaded": False}


def test_delete_voice_takes_no_argument_and_returns_the_voice() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        signature = inspect.signature(cls.delete_voice, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is SpeechVoice


def test_delete_voice_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SpeechResource.delete_voice)
    assert inspect.iscoroutinefunction(AsyncSpeechResource.delete_voice)


def test_the_docstrings_of_the_removal_separate_seen_from_upstream() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        doc = cls.delete_voice.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_a_removal_sends_one_delete_without_a_query_a_body_or_a_header(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=_BUILT_IN))
    clock = connect(handler)

    voice = await _delete(clock)

    assert isinstance(voice, SpeechVoice)
    (request,) = handler.sent
    assert request.method == "DELETE"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


async def test_the_answer_of_a_removal_shows_the_built_in_voice(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json=_BUILT_IN)))

    voice = await _delete(clock)

    assert voice.name == "built-in"
    assert voice.uploaded is False


async def test_a_removal_can_be_repeated(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_BUILT_IN))
    clock = connect(handler)

    first = await _delete(clock)
    second = await _delete(clock)

    assert first == second
    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_removal_needs_no_confirmation_argument(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=_BUILT_IN)))

    with pytest.raises(TypeError):
        await resolve(clock.client.speech.delete_voice(confirm=True))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [
        (LINUX_CAPABILITIES, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
    ],
)
async def test_a_clock_of_another_known_platform_cannot_remove(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _delete(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.platform == platform


async def test_a_clock_of_a_platform_that_is_not_known_is_asked_to_remove(
    connect: Connect,
) -> None:
    capabilities = {**TC002_CAPABILITIES, "platform": {"id": "newplatform"}}
    handler = _Clock(httpx.Response(200, json=_BUILT_IN), capabilities=capabilities)
    clock = connect(handler)

    await _delete(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_removal_that_failed_on_the_clock_is_an_api_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(500, "internalError")))

    with pytest.raises(ApiError) as caught:
        await _delete(clock)

    assert caught.value.status == 500
    assert not isinstance(caught.value, NotFoundError)


async def test_a_404_on_a_tc002_is_a_not_found_error_for_the_removal(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _delete(clock)


async def test_a_busy_clock_is_asked_again_to_remove(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        sent.append(request)
        return answers.pop(0) if answers else httpx.Response(200, json=_BUILT_IN)

    clock = connect(handler)

    assert (await _delete(clock)).uploaded is False
    assert [request.method for request in sent] == ["DELETE", "DELETE"]
    assert len(clock.sleeps) == 1


async def test_an_unreadable_answer_of_a_removal_is_an_invalid_response(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": True})))

    with pytest.raises(InvalidResponseError):
        await _delete(clock)
