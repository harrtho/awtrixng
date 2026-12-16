"""Tests for what the safe transport does with the speech voice.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.answers import TC002_CAPABILITIES
from tests.hardware import transport
from tests.hardware.transport import (
    NEVER_READ_FEATURES,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)
from tests.routes import ROUTES

_HOST = "http://clock.invalid"
_MARK = "MARKER-4172-sp"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b"--boundary\r\nContent-Disposition: form-data\r\n"]
_PATHS = [
    "/api/v1/speech",
    "/api/v1/speech/",
    "/api/v1/speech/voice",
    "/api/v1/speech/voice/",
    "/api/v1/speech/anything",
    "/api/v1/speech/voice/deeper",
    "/api/v1/speech/voice?x=1",
    "/api/v1/speech/voice/?x=1",
]
_SPELLINGS = [
    "/API/V1/Speech/Voice",
    "/api/v1/%73peech/voice",
    "/api/v1/speech/%76oice",
    "/api/v1/spee%63h/voice",
    "/api/v1/%2573peech/voice",
    "/api/v1//speech/voice",
    "//api/v1/speech/voice",
    "/api/v1/./speech/voice",
    "/api/v1/x/../speech/voice",
    "/api/v1/speech/voice/.",
    "/api/v1/speech/voice//",
    "/api/v1%2fspeech/voice",
    "/api/v1/speech%2fvoice",
    "/api/v1/speech/voice?%78=1",
    "/api/v1/speech/voice?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/speech/voice;a=b",
    "/api/v1/speech.",
    "/api/v1/speech%20",
    "/api/v1/speech%2e",
    "/api/v1/speeches",
    "/api/v1/speech-2",
]
_REASON = "the speech voice is never read or changed"
_CAPABILITIES = "/api/v1/capabilities"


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
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _PATHS)
def test_every_request_to_the_speech_voice_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_speech_voice_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/speech/voice", writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_speech_voice_shows_the_path_the_query_or_the_body(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            f"{path}&{_MARK}=1" if "?" in path else path,
            writes=writes,
            content=_MARK.encode(),
        )

    message = str(error.value)
    assert _MARK not in message
    assert "/" not in message
    assert "?" not in message
    assert "v1" not in message
    assert "upload" not in message.casefold()


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/x/speech", "/api/v1/speec", "/api/v1/voice"])
def test_the_paths_near_the_speech_voice_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_the_speech_voice_is_not_taken_for_the_voice_assistant(writes: bool) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", "/api/v1/speech/voice", writes=writes)

    assert "voice assistant" not in str(error.value)


def test_the_speech_voice_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/speech/voice")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/speech/voice", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/speech/voice?x=1", writes=writes)


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_the_speech_voice_is_refused_if_it_were_a_route_that_changes(
    method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    routes = ((method, transport._template_pattern("/api/v1/speech/voice"), "F84"),)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, "/api/v1/speech/voice", writes=True, content=b"x")


def test_no_route_of_the_speech_voice_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch("/api/v1/speech/voice") is None


def test_the_read_is_decided_on_by_the_rule_of_the_speech_voice() -> None:
    assert "F83" in NEVER_READ_FEATURES
    assert "F83" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F83" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_read_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F83"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", "/api/v1/speech/voice")
    ]


def test_the_upload_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F84" in REFUSED_FEATURES
    assert "F84" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F84" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_upload_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F84"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", "/api/v1/speech/voice")
    ]


def test_the_removal_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F85" in REFUSED_FEATURES
    assert "F85" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F85" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_removal_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F85"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", "/api/v1/speech/voice")
    ]


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=TC002_CAPABILITIES)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_speech_voice_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.speech.voice()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_speech_voice_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.speech.voice()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_no_speech_voice_removal_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.speech.delete_voice()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_speech_voice_removal_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.speech.delete_voice()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


_PACK = b"PACK-" + _MARK.encode()


@pytest.mark.parametrize("writes", [False, True])
def test_no_speech_voice_upload_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.speech.upload_voice(_PACK)

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "voice.atts" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_speech_voice_upload_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.speech.upload_voice(_PACK)

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "voice.atts" not in str(error.value)
