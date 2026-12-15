"""Tests for ``audio.state()`` of both clients and for its place in the guard."""

import base64
import inspect
from collections.abc import Callable

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AudioResource,
    AudioState,
    AuthenticationError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    RequestTimeout,
    UnavailableError,
)
from tests.answers import AUDIO_STATE, IDLE_AUDIO_STATE
from tests.clients import Connect, Driver, error_answer, resolve
from tests.hardware.transport import (
    READ_METHODS,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)
from tests.routes import ROUTES

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_PATH = b"/api/v1/audio"


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, json=IDLE_AUDIO_STATE)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _state(clock: Driver) -> AudioState:
    return await resolve(clock.client.audio.state())


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    return [(request.method, request.url.raw_path) for request in requests]


@pytest.mark.parametrize("name", ["AudioResource", "AsyncAudioResource"])
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resource_has_the_state_and_the_play_and_stop_methods() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(AudioResource)
        if not name.startswith("_") and callable(member)
    }

    assert methods == {"state", "play", "play_clip", "stop"}


@pytest.mark.parametrize("answer", [AUDIO_STATE, IDLE_AUDIO_STATE])
async def test_state_is_read(connect: Connect, answer: dict[str, object]) -> None:
    handler = _Clock(httpx.Response(200, json=answer))
    clock = connect(handler, **_LOGIN)

    state = await _state(clock)

    assert state == AudioState.model_validate(answer)
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_the_state_of_a_playing_clock_has_its_values(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=AUDIO_STATE)))

    state = await _state(clock)

    assert state.radio is not None
    assert (state.radio.playing, state.radio.station) == (True, "Example One")
    assert state.radio.decode_us == 1250
    assert state.stations is not None
    assert [station.name for station in state.stations] == [
        "Example One",
        "Example Two",
    ]


async def test_the_state_is_read_from_an_answer_with_no_keys(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={})))

    state = await _state(clock)

    assert state == AudioState()


async def test_no_request_for_the_capabilities_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _state(clock)
    await _state(clock)

    assert _sent(handler.requests) == [("GET", _PATH)] * 2


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"null",
        b'"x"',
        b'{"radio":[]}',
        b'{"radio":{"underruns":"many"}}',
        b'{"app":5}',
        b'{"stations":{}}',
        b'{"stations":[1]}',
        b'{"stations":[{"name":[]}]}',
    ],
)
async def test_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _state(clock)

    assert len(handler.requests) == 1


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _state(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [("GET", _PATH)]


async def test_busy_clock_is_retried(connect: Connect) -> None:
    handler = _Clock(
        error_answer(503, "serviceBusy"), httpx.Response(200, json=AUDIO_STATE)
    )
    clock = connect(handler)

    state = await _state(clock)

    assert state == AudioState.model_validate(AUDIO_STATE)
    assert _sent(handler.requests) == [("GET", _PATH)] * 2
    assert len(clock.sleeps) == 1


async def test_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _state(clock)

    assert _sent(handler.requests) == [("GET", _PATH)] * 3


@pytest.mark.parametrize(
    ("failure", "expected"),
    [(httpx.ConnectError, ConnectionFailed), (httpx.ReadTimeout, RequestTimeout)],
)
async def test_network_failure_is_not_retried(
    connect: Connect, failure: type[httpx.TransportError], expected: type[Exception]
) -> None:
    calls: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise failure("boom", request=request)

    clock = connect(fail)

    with pytest.raises(expected):
        await _state(clock)

    assert len(calls) == 1


def test_both_clients_have_the_same_method() -> None:
    sync = awtrixng.AudioResource.state
    asynchronous = awtrixng.AsyncAudioResource.state

    assert not inspect.iscoroutinefunction(sync)
    assert inspect.iscoroutinefunction(asynchronous)
    assert inspect.signature(sync) == inspect.signature(asynchronous)
    assert inspect.signature(sync).return_annotation in (AudioState, "AudioState")


def test_the_route_of_the_state_is_a_read_in_the_table() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F32"]

    assert (route.method, route.path) == ("GET", "/api/v1/audio")


# The guard of the hardware tests. Only the read of the state may pass at the
# audio path, and no change under it, whatever the options.
_HOST = "http://clock.invalid"
_NON_READS = ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE")
_AUDIO_PATHS = [
    "/api/v1/audio",
    "/api/v1/audio/",
    "/api/v1/audio/play",
    "/api/v1/audio/stop",
    "/api/v1/audio/stations",
    "/api/v1/audio/stations/",
    "/api/v1/audio/anything",
    "/API/V1/AUDIO",
    "/api/v1/Audio/Stations",
    "/api/v1/%61udio",
    "/api/v1/%41udio",
    "/api/v1/%2561udio",
    "/api/v1//audio",
    "//api/v1/audio",
    "/api/v1/audio//",
    "/api/v1/./audio",
    "/api/v1/x/../audio",
    "/api/v1/audio/.",
    "/api/v1/audio/../audio",
    "/api/v1/audio/x/..",
    "/api/v1/%2e/audio",
    "/api/v1/audio%2fstations",
    "/api/v1/audio?x=1",
    "/api/v1/audio/stations?x=1",
    "/api/v1/audio#x",
    "/api/v1\\audio",
]
_BODIES = [None, b"", b"{}", b'{"stations":[]}', b"[]", b"null"]


def _check(
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/audio",
        "/API/V1/Audio",
        "/api/v1/%61udio",
        "/api/v1//audio",
        "/api/v1/./audio",
        "/api/v1/audio?x=1",
    ],
)
def test_the_state_may_be_read(method: str, path: str, writes: bool) -> None:
    _check(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _NON_READS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _AUDIO_PATHS)
def test_no_change_under_the_audio_path_passes(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "header",
    [
        "X-HTTP-Method-Override",
        "x-http-method",
        "X-Method-Override",
        "X-Original-Method",
    ],
)
@pytest.mark.parametrize("override", ["PUT", "POST", "DELETE", "GET"])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PUT"])
def test_the_method_cannot_be_overridden_at_the_audio_path(
    method: str, override: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, "/api/v1/audio", writes=writes, headers={header: override})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/audio/play", "/api/v1/audio/stop"])
@pytest.mark.parametrize("method", ["GET", "HEAD", *_NON_READS])
def test_playing_and_stopping_are_refused_with_every_method(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("content", [b"x", b"{}", b'{"a":1}'])
def test_a_read_of_the_state_with_a_body_is_refused(
    method: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, "/api/v1/audio", writes=False, content=content)


@pytest.mark.parametrize(
    ("feature", "path"),
    [("F33", "/api/v1/audio/play"), ("F34", "/api/v1/audio/stop")],
)
def test_playing_and_stopping_are_decided_against(feature: str, path: str) -> None:
    (route,) = [route for route in ROUTES if route.feature == feature]

    assert (route.method, route.path) == ("POST", path)
    assert feature in REFUSED_FEATURES
    assert feature not in REVERSIBLE_FEATURES


def test_the_route_of_the_state_is_neither_reversible_nor_refused() -> None:
    # It is a read, so it is decided on by being a GET route of the table.
    assert "F32" not in REVERSIBLE_FEATURES
    assert "F32" not in REFUSED_FEATURES


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_reads_the_state_through_the_guard(writes: bool) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=IDLE_AUDIO_STATE)

    with awtrixng.AwtrixClient(
        _HOST, transport=SafeTransport(httpx.MockTransport(answer), writes=writes)
    ) as client:
        state = client.audio.state()
    async with awtrixng.AsyncAwtrixClient(
        _HOST, transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes)
    ) as async_client:
        async_state = await async_client.audio.state()

    assert state == async_state == AudioState.model_validate(IDLE_AUDIO_STATE)
    assert _sent(seen) == [("GET", _PATH)] * 2


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_cannot_play_or_stop_through_the_guard(writes: bool) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    with awtrixng.AwtrixClient(
        _HOST, transport=SafeTransport(httpx.MockTransport(answer), writes=writes)
    ) as client:
        calls: list[Callable[[], None]] = [
            lambda: client.audio.play("ding"),
            lambda: client.audio.play([awtrixng.Sound.rtttl("a:d=4:c", loop=True)]),
            lambda: client.audio.stop(),
            lambda: client.audio.stop("radio"),
        ]
        for call in calls:
            with pytest.raises(RefusedRequestError):
                call()
    async with awtrixng.AsyncAwtrixClient(
        _HOST, transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes)
    ) as async_client:
        with pytest.raises(RefusedRequestError):
            await async_client.audio.play("ding")
        with pytest.raises(RefusedRequestError):
            await async_client.audio.play([awtrixng.Sound.rtttl("a:d=4:c")])
        with pytest.raises(RefusedRequestError):
            await async_client.audio.stop()
        with pytest.raises(RefusedRequestError):
            await async_client.audio.stop("alert")
        with pytest.raises(RefusedRequestError):
            await async_client.audio.stop("radio")

    # Nothing reached the transport below, so no byte was sent.
    assert seen == []
