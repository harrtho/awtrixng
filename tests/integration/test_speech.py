"""Tests of the methods of ``speech`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. By the
upstream description the route ``/api/v1/speech/voice`` exists only on a TC002
that has a speaker, and awtrix-linux has it only if it was started with
``--board tc002`` and ``--speech-voice``. A plain container, whose platform is
``linux``, did not offer it: every request to it was answered with 404 and the
code ``notFound`` for a GET, a PUT, a DELETE and a POST (with a multipart file
and with a raw body), and the capabilities had no key for it (``audio.speech``
was false). The library raised ``UnsupportedFeatureError`` for ``voice``,
``upload_voice`` and ``delete_voice`` after it had read the capabilities, and
sent nothing else.

A TC002 was not observed. Two tests replace the platform id in the answer to the
capabilities with ``tc002`` (the recording transport, ``_as_tc002``) to see what
the client then does: the calls were sent, once each, and answered with 404 by
the program, which the library raised as ``NotFoundError``.

A container with the board ``tc002`` did not start here: it stopped with the
message ``Display startup failed: open TC002 SPI: No such file or directory``.
The answers of the route itself (the voice object, the limits, 400, 413 and 507)
are the upstream description and were not seen.

Every test is skipped if the target answers the route with anything but 404, as a
real voice would then be read or changed. A real clock is never reached.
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
)
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/speech/voice"
_CAPABILITIES = "/api/v1/capabilities"
_FEATURE = "a speech voice"
_PACK = b"not a voice pack"


@pytest.fixture(scope="module", autouse=True)
def _has_no_speech_voice(linux_url: str) -> None:
    """Skip every test unless the target has no route for a speech voice."""
    try:
        answer = httpx.get(f"{linux_url}{_PATH}", timeout=10)
    except httpx.HTTPError:
        pytest.fail("the target cannot be asked for the route of the speech voice")
    if answer.status_code != 404:
        pytest.skip("the target has a speech voice, which must not be changed")


class _Recorded:
    """The requests that a client sent, as method and path."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []


def _as_tc002(answer: httpx.Response) -> httpx.Response:
    capabilities = answer.json()
    capabilities["platform"] = {"id": "tc002"}
    return httpx.Response(200, json=capabilities)


class _SyncTransport(httpx.BaseTransport):
    def __init__(self, recorded: _Recorded, *, as_tc002: bool) -> None:
        self._inner = httpx.HTTPTransport()
        self._recorded = recorded
        self._as_tc002 = as_tc002

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._recorded.sent.append((request.method, request.url.path))
        answer = self._inner.handle_request(request)
        if not self._as_tc002 or request.url.path != _CAPABILITIES:
            return answer
        answer.read()
        return _as_tc002(answer)

    def close(self) -> None:
        self._inner.close()


class _AsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, recorded: _Recorded, *, as_tc002: bool) -> None:
        self._inner = httpx.AsyncHTTPTransport()
        self._recorded = recorded
        self._as_tc002 = as_tc002

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self._recorded.sent.append((request.method, request.url.path))
        answer = await self._inner.handle_async_request(request)
        if not self._as_tc002 or request.url.path != _CAPABILITIES:
            return answer
        await answer.aread()
        return _as_tc002(answer)

    async def aclose(self) -> None:
        await self._inner.aclose()


async def _recording(
    kind: str, url: str, recorded: _Recorded, *, as_tc002: bool
) -> AsyncIterator[_Clock]:
    if kind == "sync":
        with AwtrixClient(
            url, transport=_SyncTransport(recorded, as_tc002=as_tc002)
        ) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(
            url, transport=_AsyncTransport(recorded, as_tc002=as_tc002)
        ) as async_client:
            yield async_client


@pytest.fixture(params=["sync", "async"])
async def plain(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[tuple[_Clock, _Recorded]]:
    """Return a client that reports what the program reports, with its requests."""
    recorded = _Recorded()
    async for client in _recording(request.param, linux_url, recorded, as_tc002=False):
        yield client, recorded


@pytest.fixture(params=["sync", "async"])
async def as_tc002(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[tuple[_Clock, _Recorded]]:
    """Return a client that reads the platform of the program as ``tc002``."""
    recorded = _Recorded()
    async for client in _recording(request.param, linux_url, recorded, as_tc002=True):
        yield client, recorded


def _calls(clock: _Clock) -> list[Any]:
    return [
        lambda: clock.speech.voice(),
        lambda: clock.speech.upload_voice(_PACK),
        lambda: clock.speech.delete_voice(),
    ]


def test_the_capabilities_name_the_platform_linux_and_no_route(linux_url: str) -> None:
    answer = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json()

    assert answer["platform"]["id"] == "linux"
    assert answer["audio"]["speech"] is False
    assert not [key for key in answer if "speech" in key.lower()]


@pytest.mark.parametrize("index", [0, 1, 2], ids=["voice", "upload", "delete"])
async def test_a_call_is_an_unsupported_feature_and_sends_only_the_capabilities(
    plain: tuple[_Clock, _Recorded], index: int
) -> None:
    clock, recorded = plain

    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(_calls(clock)[index]())

    assert (caught.value.feature, caught.value.platform) == (_FEATURE, "linux")
    assert recorded.sent == [("GET", _CAPABILITIES)]


@pytest.mark.parametrize(
    ("method", "files"),
    [
        ("GET", None),
        ("DELETE", None),
        ("PUT", None),
        ("POST", {"voice": ("voice.atts", _PACK, "application/octet-stream")}),
    ],
)
def test_a_raw_request_is_answered_with_404(
    linux_url: str, method: str, files: dict[str, Any] | None
) -> None:
    answer = httpx.request(method, f"{linux_url}{_PATH}", files=files, timeout=10)

    assert answer.status_code == 404
    assert answer.json()["error"]["code"] == "notFound"


def test_a_raw_request_with_a_raw_body_is_answered_with_404(linux_url: str) -> None:
    answer = httpx.post(
        f"{linux_url}{_PATH}",
        content=_PACK,
        headers={"Content-Type": "application/octet-stream"},
        timeout=10,
    )

    assert answer.status_code == 404
    assert answer.json()["error"]["code"] == "notFound"


@pytest.mark.parametrize(
    ("index", "method"),
    [(0, "GET"), (1, "POST"), (2, "DELETE")],
    ids=["voice", "upload", "delete"],
)
async def test_a_call_to_a_platform_that_reads_as_tc002_is_sent_and_not_found(
    as_tc002: tuple[_Clock, _Recorded], index: int, method: str
) -> None:
    clock, recorded = as_tc002

    with pytest.raises(NotFoundError) as caught:
        await resolve(_calls(clock)[index]())

    assert caught.value.status == 404
    assert caught.value.code == "notFound"
    assert recorded.sent.count((method, _PATH)) == 1
