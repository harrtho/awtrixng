"""Tests for what the safe transport does with the voice assistant.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    VoiceUpdate,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES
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
_MARK = "MARKER-6613-vq"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"wakeWord":true}']
_PATHS = [
    "/api/v1/voice",
    "/api/v1/voice/",
    "/api/v1/voice/start",
    "/api/v1/voice/start/",
    "/api/v1/voice/anything",
    "/api/v1/voice/anything/deeper",
    "/api/v1/voice?x=1",
    "/api/v1/voice?token=1",
    "/api/v1/voice/?x=1",
    "/api/v1/voice/start?x=1",
]
_SPELLINGS = [
    "/API/V1/Voice",
    "/api/v1/VOICE/Start",
    "/api/v1/%76oice",
    "/api/v1/%76oice/start",
    "/api/v1/voi%63e",
    "/api/v1/%2576oice",
    "/api/v1/%25%37%36oice",
    "/api/v1//voice",
    "//api/v1/voice",
    "/api/v1/./voice",
    "/api/v1/x/../voice",
    "/api/v1/voice/.",
    "/api/v1/voice/../voice",
    "/api/v1/voice//",
    "/api/v1%2fvoice",
    "/api/v1/voice%2fstart",
    "/api/v1/voice?%78=1",
    "/api/v1/voice?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/voice;a=b",
    "/api/v1/voice;a=b?x=1",
    "/api/v1/voice.",
    "/api/v1/voice./start",
    "/api/v1/voice%20",
    "/api/v1/voice%2e",
    "/api/v1/voices",
    "/api/v1/voicex",
    "/api/v1/voice-2",
]
_REASON = "the voice assistant is never read or changed"
# The clock gets the headers of the web UI, which a rule of its own refuses first.
_WEB_UI_REASON = "the routes of the web UI are never used"
_CAPABILITIES = "/api/v1/capabilities"
_WITH_VOICE = {**LINUX_CAPABILITIES, "voice": True}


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
def test_every_request_to_the_voice_assistant_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_voice_assistant_is_refused(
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
        _check("GET", "/api/v1/voice", writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_voice_assistant_shows_the_path_the_query_or_the_body(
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
    assert "start" not in message.casefold()
    assert "?" not in message
    assert "v1" not in message


# What the guard says to a path that is near the voice assistant but does not start
# like it: the rule does not catch these, and the table of routes decides.
@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/x/voice", "/api/v1/vo-ice"])
def test_the_paths_near_the_voice_assistant_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_the_voice_of_the_speech_is_not_refused_as_the_voice_assistant(
    writes: bool,
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", "/api/v1/speech/voice", writes=writes)

    assert _REASON not in str(error.value)


def test_the_voice_assistant_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/voice")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/voice", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/voice?x=1", writes=writes)


def test_the_state_is_decided_on_by_the_rule_of_the_voice_assistant() -> None:
    assert "F80" in NEVER_READ_FEATURES
    assert "F80" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_the_state_of_the_voice_assistant_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F80"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", "/api/v1/voice")
    ]


def test_changing_the_settings_is_refused_with_every_option_and_is_no_other_route() -> (
    None
):
    assert "F81" in REFUSED_FEATURES
    assert "F81" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F81" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_change_of_the_settings_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F81"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", "/api/v1/voice")
    ]


def test_the_voice_assistant_is_refused_if_it_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes = (("POST", transport._template_pattern("/api/v1/voice"), "F81"),)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("POST", "/api/v1/voice", writes=True)


def test_starting_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F82" in REFUSED_FEATURES
    assert "F82" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F82" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_start_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F82"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", "/api/v1/voice/start")
    ]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("option", [True, False])
def test_the_start_is_refused_for_every_method_body_and_option(
    option: bool, content: bytes | None, method: str, writes: bool
) -> None:
    headers = {"X-Awtrix-Voice": "1", "Origin": _HOST} if option else None

    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            "/api/v1/voice/start",
            writes=writes,
            content=content,
            headers=headers,
        )

    assert str(error.value) in {
        f"{method}: refused, {_REASON}",
        f"{method}: refused, {_WEB_UI_REASON}",
    }


def test_the_voice_assistant_is_refused_if_the_start_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes = (("POST", transport._template_pattern("/api/v1/voice/start"), "F82"),)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("POST", "/api/v1/voice/start", writes=True)


def test_no_route_of_the_voice_assistant_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch("/api/v1/voice") is None
        assert pattern.fullmatch("/api/v1/voice/start") is None


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=_WITH_VOICE)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_voice_state_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.voice.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_voice_state_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.voice.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_no_voice_update_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.voice.update(VoiceUpdate(token=_MARK))

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_voice_update_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.voice.update(VoiceUpdate(token=_MARK))

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_even_read_the_capabilities(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.voice.update(VoiceUpdate(token=_MARK))

    assert inner.paths == []


@pytest.mark.parametrize("writes", [False, True])
def test_no_voice_start_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.voice.start()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "start" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_voice_start_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON):
            await client.voice.start()

    assert inner.paths == [_CAPABILITIES]


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_start_or_read_anything(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.voice.start()

    assert inner.paths == []
