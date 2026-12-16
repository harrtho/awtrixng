"""Tests for ``voice.update`` of both clients."""

import inspect
import logging
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from awtrixng import (
    ApiError,
    AsyncVoiceResource,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedFeatureError,
    VoiceResource,
    VoiceUpdate,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/voice"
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


async def _update(clock: Driver, update: VoiceUpdate | None = None) -> None:
    await resolve(clock.client.voice.update(update or VoiceUpdate(wake_word=True)))


def test_update_takes_one_argument_and_returns_nothing() -> None:
    for cls in (VoiceResource, AsyncVoiceResource):
        signature = inspect.signature(cls.update, eval_str=True)

        assert list(signature.parameters) == ["self", "update"]
        assert signature.parameters["update"].annotation is VoiceUpdate
        assert signature.return_annotation is None


def test_update_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(VoiceResource.update)
    assert inspect.iscoroutinefunction(AsyncVoiceResource.update)


def test_the_docstrings_name_the_option_the_upstream_description_and_the_follow_up() -> (
    None
):
    for cls in (VoiceResource, AsyncVoiceResource):
        doc = cls.update.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert "state()" in doc
        assert "clear_token=True" in doc
        assert "TC002" in doc


async def test_an_allowed_update_sends_one_post_with_the_marker_and_the_origin(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _update(clock, VoiceUpdate(wake_word=True, wake_cutoff=None))

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "POST"
    assert request.url.query == b""
    assert request.headers["X-Awtrix-Voice"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert request.headers["Content-Type"] == "application/json"
    assert request.content == b'{"wakeWord":true,"wakeCutoff":null}'


async def test_the_capabilities_request_carries_no_web_ui_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _update(clock)

    assert _web_ui_names(handler.requests[0]) == set()
    assert handler.requests[0].url.path == _CAPABILITIES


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

    await _update(clock)

    (request,) = handler.sent
    assert request.headers["Origin"] == origin
    assert request.headers["Origin"] == "http://" + request.headers["Host"]


async def test_a_client_without_the_option_sends_nothing_and_reads_no_capabilities(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(WebUiRoutesDisabledError):
        await _update(clock)

    assert handler.requests == []


async def test_a_client_with_the_option_off_sends_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=False)

    with pytest.raises(WebUiRoutesDisabledError):
        await _update(clock, VoiceUpdate(token=f"{_MARK}-a"))

    assert handler.requests == []


async def test_the_refusal_does_not_show_the_token(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(WebUiRoutesDisabledError) as caught:
        await _update(clock, VoiceUpdate(token=f"{_MARK}-a"))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_post(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_VOICE)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _update(clock)

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "changing the voice assistant"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _update(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_capabilities_stay_cached_after_an_update(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _update(clock)
    await _update(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_token_of_4096_quotation_marks_is_refused_before_it_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _update(clock, VoiceUpdate(token='"' * 4096))

    # Only the capabilities were read, and no request had the web UI headers.
    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert "8192" in str(caught.value)
    assert '"' * 10 not in str(caught.value)


async def test_a_body_of_8192_bytes_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _update(clock, VoiceUpdate(token='"' * ((8192 - 12) // 2)))

    (request,) = handler.sent
    assert len(request.content) == 8192


async def test_a_busy_clock_is_asked_again_with_the_same_headers_and_body(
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

    await _update(clock, VoiceUpdate(assistant="ha"))

    first, second = seen
    assert first.content == second.content == b'{"assistant":"ha"}'
    assert first.headers["X-Awtrix-Voice"] == second.headers["X-Awtrix-Voice"] == "1"
    assert first.headers["Origin"] == second.headers["Origin"]
    assert len(second.headers.get_list("Origin")) == 1
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "voiceUnavailable", ConflictError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _update(clock)

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.sent) == 1


async def test_the_field_of_a_422_is_named(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(422, "validationFailed")), **_OPTION)

    with pytest.raises(InvalidValueError) as caught:
        await _update(clock)

    assert caught.value.field == "name"


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")), **_OPTION)

    with pytest.raises(NotFoundError):
        await _update(clock)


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
        await _update(clock)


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
        await _update(clock)

    assert _MARK not in str(caught.value)


async def test_an_invalid_update_sends_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    with pytest.raises(ValueError, match="sets nothing"):
        await _update_raw(clock, VoiceUpdate())
    with pytest.raises(ValueError, match="must be a VoiceUpdate"):
        await _update_raw(clock, {"wake_word": True})

    assert handler.requests == []


async def test_an_update_after_a_failed_assignment_sends_nothing(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    update = VoiceUpdate(token=f"{_MARK}-a", wake_word=True)
    with pytest.raises(ValidationError):
        update.clear_token = True

    with pytest.raises(ValueError, match="invalid value") as caught:
        await _update(clock, update)

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert handler.requests == []


async def _update_raw(clock: Driver, update: Any) -> None:
    await resolve(clock.client.voice.update(update))


async def test_the_token_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock(error_answer(500, "internalError"))
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    with pytest.raises(ApiError) as caught:
        await _update(clock, VoiceUpdate(token=f"{_MARK}-a", url="http://home"))

    assert caplog.records
    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK in handler.sent[0].content.decode()


async def test_a_logged_update_holds_no_setting(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    await _update(clock, VoiceUpdate(url=f"http://{_MARK}.invalid", pipeline=_MARK))

    assert caplog.records
    assert _MARK not in caplog.text
