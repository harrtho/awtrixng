"""Tests of ``audio.play_clip`` against awtrix-linux.

awtrix-linux has no audio output and reports ``audio.clip`` as false, so no
clip is played or heard. Without the flag, the clients refuse a clip before they
send it. To see how the program answers a clip that the clients send, the tests
read the answer to the capabilities with the flag set to true. Nothing else of
the traffic is changed. This is only done against awtrix-linux: the module fails
before any test if the target reports an audio flag as true, so that a clock
that could play the clip never gets one. A real clock is never reached.

The answers were seen on awtrix-linux 1.3.0, not on a clock. The program
answered 503 (``unavailable``, ``no clip playback``) to every clip that it
read, whatever its type or content, also to one of exactly 2 MiB and to one of
2 MiB and a byte, and 422 to an empty body. A body of 9 MiB was answered with
413. The program did not check the content
type of the clip.

Nothing here changes the clock: the audio state is read before and after.
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    PayloadTooLargeError,
    UnavailableError,
    UnsupportedFeatureError,
)
from awtrixng._requests.limits import LARGE_LIMIT
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/audio/clip"
_CAPABILITIES = "/api/v1/capabilities"
_WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(32)
_MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(64)
_OTHER = b"OggS" + bytes(64)


@pytest.fixture(scope="module", autouse=True)
def _has_no_audio(linux_url: str) -> None:
    """Fail unless the target reports every audio flag as false.

    A target with audio would make a noise, so no test of this module runs then.
    """
    try:
        flags = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json().get("audio")
    except (httpx.HTTPError, ValueError, AttributeError):
        pytest.fail(
            "the capabilities of the target cannot be read, so nothing is played"
        )
    if not isinstance(flags, dict) or not flags:
        pytest.fail("the target reports no audio flags, so nothing is played")
    on = sorted(name for name, value in flags.items() if value is not False)
    if on:
        pytest.fail(f"the target has audio, so nothing is played: {on}")


def _with_the_flag(answer: httpx.Response) -> httpx.Response:
    """Return the answer to the capabilities with ``audio.clip`` set to true."""
    capabilities = answer.json()
    capabilities["audio"]["clip"] = True
    return httpx.Response(200, json=capabilities)


class _SyncTransport(httpx.BaseTransport):
    def __init__(self, sent: list[str]) -> None:
        self._inner = httpx.HTTPTransport()
        self._sent = sent

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._sent.append(request.url.path)
        answer = self._inner.handle_request(request)
        if request.url.path != _CAPABILITIES:
            return answer
        answer.read()
        return _with_the_flag(answer)

    def close(self) -> None:
        self._inner.close()


class _AsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, sent: list[str]) -> None:
        self._inner = httpx.AsyncHTTPTransport()
        self._sent = sent

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self._sent.append(request.url.path)
        answer = await self._inner.handle_async_request(request)
        if request.url.path != _CAPABILITIES:
            return answer
        await answer.aread()
        return _with_the_flag(answer)

    async def aclose(self) -> None:
        await self._inner.aclose()


class _Sent:
    """The clock under test, with the paths that it requested."""

    def __init__(self, clock: _Clock, paths: list[str]) -> None:
        self.clock = clock
        self.paths = paths


@pytest.fixture(params=["sync", "async"])
async def flagged(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[_Sent]:
    """Return a client that reads ``audio.clip`` as true, once of each kind."""
    paths: list[str] = []
    if request.param == "sync":
        with AwtrixClient(linux_url, transport=_SyncTransport(paths)) as sync_client:
            yield _Sent(sync_client, paths)
    else:
        async with AsyncAwtrixClient(
            linux_url, transport=_AsyncTransport(paths)
        ) as async_client:
            yield _Sent(async_client, paths)


async def _unavailable(clock: _Clock, source: Any) -> UnavailableError:
    with pytest.raises(UnavailableError) as error:
        await resolve(clock.audio.play_clip(source))
    return error.value


def _clip_requests(paths: list[str]) -> list[str]:
    return [path for path in paths if path == _PATH]


# What the clients do with the capabilities of the program.


async def test_a_clock_without_the_flag_is_not_sent_a_clip(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    original = clock._http.request

    def counting(*args: Any, **kwargs: Any) -> Any:
        sent.append(str(kwargs.get("url")))
        return original(*args, **kwargs)

    monkeypatch.setattr(clock._http, "request", counting)

    with pytest.raises(UnsupportedFeatureError) as error:
        await resolve(clock.audio.play_clip(_WAV))

    assert (error.value.feature, error.value.platform) == ("an audio clip", "linux")
    assert [url for url in sent if url.endswith(_PATH)] == []


# How the program answers a clip that is sent.


@pytest.mark.parametrize("data", [_WAV, _MP3, _OTHER, b"x"])
async def test_a_clip_is_answered_with_what_the_clock_lacks(
    flagged: _Sent, data: bytes
) -> None:
    error = await _unavailable(flagged.clock, data)

    assert (error.status, error.code, error.message) == (
        503,
        "unavailable",
        "no clip playback",
    )
    assert _clip_requests(flagged.paths) == [_PATH]


async def test_the_other_kinds_of_data_are_answered_alike(flagged: _Sent) -> None:
    await _unavailable(flagged.clock, bytearray(_WAV))
    await _unavailable(flagged.clock, memoryview(_MP3))

    assert _clip_requests(flagged.paths) == [_PATH, _PATH]


async def test_a_file_is_answered_like_its_data(flagged: _Sent, tmp_path: Path) -> None:
    (tmp_path / "ding.wav").write_bytes(_WAV)

    error = await _unavailable(flagged.clock, tmp_path / "ding.wav")

    assert (error.status, error.message) == (503, "no clip playback")


async def test_a_clip_is_not_retried_when_the_clock_cannot_play_it(
    flagged: _Sent,
) -> None:
    await _unavailable(flagged.clock, _WAV)

    assert _clip_requests(flagged.paths) == [_PATH]


async def test_a_clip_of_exactly_2_mib_is_sent(flagged: _Sent) -> None:
    data = _WAV + bytes(LARGE_LIMIT - len(_WAV))

    error = await _unavailable(flagged.clock, data)

    assert error.status == 503
    assert _clip_requests(flagged.paths) == [_PATH]


async def test_a_clip_of_more_than_2_mib_is_not_sent(flagged: _Sent) -> None:
    data = _WAV + bytes(LARGE_LIMIT + 1 - len(_WAV))

    with pytest.raises(PayloadTooLargeError):
        await resolve(flagged.clock.audio.play_clip(data))

    assert _clip_requests(flagged.paths) == []


async def test_empty_data_is_not_sent(flagged: _Sent) -> None:
    with pytest.raises(ValueError, match="a clip needs data"):
        await resolve(flagged.clock.audio.play_clip(b""))

    assert _clip_requests(flagged.paths) == []


async def test_the_audio_state_is_the_same_after_a_clip(flagged: _Sent) -> None:
    before = await resolve(flagged.clock.audio.state())

    await _unavailable(flagged.clock, _WAV)

    assert await resolve(flagged.clock.audio.state()) == before


# What the program does on its own, which the clients never ask for.


def _post(linux_url: str, content: bytes, content_type: str) -> httpx.Response:
    return httpx.post(
        linux_url + _PATH,
        content=content,
        headers={"Content-Type": content_type},
        timeout=60,
    )


@pytest.mark.parametrize(
    "content_type", ["audio/wav", "audio/mpeg", "application/octet-stream"]
)
def test_the_content_type_is_not_checked(linux_url: str, content_type: str) -> None:
    answer = _post(linux_url, _WAV, content_type)

    assert answer.status_code == 503
    assert answer.json()["error"]["message"] == "no clip playback"


def test_an_empty_body_is_refused(linux_url: str) -> None:
    answer = _post(linux_url, b"", "audio/wav")

    assert answer.status_code == 422
    assert answer.json()["error"] == {
        "code": "validationFailed",
        "message": "body required",
    }


def test_a_body_of_more_than_2_mib_is_taken_by_the_program(linux_url: str) -> None:
    # The limit of 2 MiB is the one of this library, not the one of the program.
    answer = _post(linux_url, _WAV + bytes(LARGE_LIMIT), "audio/wav")

    assert answer.status_code == 503


def test_a_body_of_9_mib_is_refused_with_413(linux_url: str) -> None:
    answer = _post(linux_url, bytes(9 * 1024 * 1024), "audio/wav")

    assert answer.status_code == 413
    assert answer.json()["error"]["code"] == "payloadTooLarge"


def test_the_route_takes_post_only(linux_url: str) -> None:
    answer = httpx.get(linux_url + _PATH, timeout=10)

    assert answer.status_code == 405
    assert answer.json()["error"]["message"] == "allowed: POST"
