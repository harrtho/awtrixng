"""Tests of the methods of ``voice`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. By the
upstream description the routes of the voice assistant exist only where the
capability flag ``voice`` is true, and awtrix-linux reports it only where it can
listen and speak. A plain container did not report it: the answer to the
capabilities had no key ``voice``, and every request to ``/api/v1/voice`` and
``/api/v1/voice/start`` was answered with 404 and the code ``notFound``, whatever
its method and with or without the headers of the web UI. The library raised
``UnsupportedFeatureError`` for ``state``, ``update`` and ``start``, and
``WebUiRoutesDisabledError`` before anything else for ``update`` and ``start``
without ``allow_web_ui_routes=True``.

Every test reads the capabilities first and is skipped if the target reports
``voice`` as true, as a real assistant would then be changed or started. A real
clock is never reached. The state, the settings, the limits, the token and the
answers of the assistant are the upstream description and were not seen here.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    NotFoundError,
    UnsupportedFeatureError,
    VoiceUpdate,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/voice"
_START = "/api/v1/voice/start"
_CAPABILITIES = "/api/v1/capabilities"
_MARKER = "X-Awtrix-Voice"
_BODY = b'{"wakeWord":true}'
_JSON = {"Content-Type": "application/json"}


@pytest.fixture(scope="module", autouse=True)
def _has_no_voice(linux_url: str) -> None:
    """Skip every test unless the target reports no voice assistant."""
    try:
        answer = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json()
    except (httpx.HTTPError, ValueError):
        pytest.fail("the capabilities of the target cannot be read")
    if isinstance(answer, dict) and answer.get("voice", False) is not False:
        pytest.skip("the target reports voice, so a real assistant would be used")


@pytest.fixture(params=["sync", "async"])
async def allowing(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[_Clock]:
    """Return a client of the checked program that may send the web UI headers."""
    if request.param == "sync":
        with AwtrixClient(linux_url, allow_web_ui_routes=True) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(
            linux_url, allow_web_ui_routes=True
        ) as async_client:
            yield async_client


def _raw(
    url: str, method: str, path: str, headers: dict[str, str], body: bytes = b""
) -> httpx.Response:
    return httpx.request(
        method, url + path, headers=headers, content=body or None, timeout=10
    )


def _web_ui_headers(url: str) -> dict[str, str]:
    return {_MARKER: "1", "Origin": "http://" + httpx.URL(url).netloc.decode()}


def _by_hand(
    method: str, path: str, *, marker: bool = False, body: object | None = None
) -> Operation[Any]:
    if body is None:
        return Operation(
            method=method,
            path=path,
            parse=parse_ok,
            web_ui_header=_MARKER if marker else None,
        )
    return Operation(
        method=method,
        path=path,
        parse=parse_ok,
        json_body=body,
        web_ui_header=_MARKER if marker else None,
    )


def test_the_capabilities_hold_no_flag_voice(linux_url: str) -> None:
    answer = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json()

    assert "voice" not in answer or answer["voice"] is False


async def test_the_state_is_an_unsupported_feature(clock: _Clock) -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(clock.voice.state())

    assert caught.value.feature == "the voice assistant state"
    assert caught.value.platform == "linux"


async def test_the_update_is_an_unsupported_feature(allowing: _Clock) -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(allowing.voice.update(VoiceUpdate(wake_word=True)))

    assert caught.value.feature == "changing the voice assistant"


async def test_the_start_is_an_unsupported_feature(allowing: _Clock) -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(allowing.voice.start())

    assert caught.value.feature == "starting the voice assistant"


async def test_a_client_without_the_option_is_refused_before_the_capabilities(
    clock: _Clock,
) -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        await resolve(clock.voice.update(VoiceUpdate(wake_word=True)))
    with pytest.raises(WebUiRoutesDisabledError):
        await resolve(clock.voice.start())


async def test_a_state_read_by_hand_is_answered_with_404(clock: _Clock) -> None:
    with pytest.raises(NotFoundError) as caught:
        await resolve(clock._send(_by_hand("GET", _PATH)))

    assert caught.value.status == 404
    assert caught.value.code == "notFound"


async def test_an_update_by_hand_with_the_headers_is_answered_with_404(
    allowing: _Clock,
) -> None:
    operation = _by_hand("POST", _PATH, marker=True, body={"wakeWord": True})

    with pytest.raises(NotFoundError) as caught:
        await resolve(allowing._send(operation))

    assert caught.value.status == 404
    assert caught.value.code == "notFound"


async def test_a_start_by_hand_with_the_headers_is_answered_with_404(
    allowing: _Clock,
) -> None:
    with pytest.raises(NotFoundError) as caught:
        await resolve(allowing._send(_by_hand("POST", _START, marker=True)))

    assert caught.value.status == 404
    assert caught.value.code == "notFound"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", _PATH, b""),
        ("POST", _PATH, _BODY),
        ("POST", _START, b""),
        ("GET", _START, b""),
        ("DELETE", _PATH, b""),
    ],
)
@pytest.mark.parametrize("headers", [False, True], ids=["bare", "web-ui"])
def test_a_raw_request_is_answered_with_404_and_never_with_403(
    linux_url: str, method: str, path: str, body: bytes, headers: bool
) -> None:
    sent = {**_JSON, **(_web_ui_headers(linux_url) if headers else {})}

    answer = _raw(linux_url, method, path, sent, body)

    assert answer.status_code == 404
    assert answer.json()["error"]["code"] == "notFound"
