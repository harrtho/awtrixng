"""Tests for ``audio.play_clip`` of both clients and ``detect_clip_type``."""

import errno
from pathlib import Path
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    DeviceBusyError,
    InvalidResponseError,
    InvalidValueError,
    PayloadTooLargeError,
    UnavailableError,
    UnsupportedFeatureError,
)
from awtrixng._requests.audio import detect_clip_type, play_clip
from awtrixng._requests.limits import LARGE_LIMIT
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, error_answer, ok_answer, resolve
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/audio/clip"
_CAPABILITIES = "/api/v1/capabilities"
_WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(32)
_MP3_TAG = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(64)
_MP3_FRAME = b"\xff\xfb\x90\x00" + bytes(64)
_OTHER = b"OggS" + bytes(64)


class _Clock:
    """A handler that answers the capabilities and then every request in turn."""

    def __init__(
        self, *answers: httpx.Response, capabilities: dict[str, Any] | None = None
    ) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.capabilities = TC002_CAPABILITIES if capabilities is None else capabilities
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


# The type of a clip.


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (_WAV, "audio/wav"),
        (_MP3_TAG, "audio/mpeg"),
        (_MP3_FRAME, "audio/mpeg"),
        (b"\xff\xe3" + bytes(10), "audio/mpeg"),
        (b"\xff\xf3\x00", "audio/mpeg"),
        (b"ID3", "audio/mpeg"),
        (_OTHER, "application/octet-stream"),
        (b"RIFF\x00\x00\x00\x00AVI " + bytes(8), "application/octet-stream"),
        (b"RIFF\x00\x00\x00\x00WAV", "application/octet-stream"),
        (b"RIFF", "application/octet-stream"),
        (b"WAVE" + bytes(20), "application/octet-stream"),
        (b"\xff\xc0\x00", "application/octet-stream"),
        (b"\xff", "application/octet-stream"),
        (b"ID", "application/octet-stream"),
        (b"id3" + bytes(10), "application/octet-stream"),
        (b"", "application/octet-stream"),
    ],
)
def test_the_type_is_taken_from_the_first_bytes(data: bytes, expected: str) -> None:
    assert detect_clip_type(data) == expected
    assert detect_clip_type(bytearray(data)) == expected
    assert detect_clip_type(memoryview(data)) == expected


# What is sent.


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (_WAV, "audio/wav"),
        (_MP3_TAG, "audio/mpeg"),
        (_MP3_FRAME, "audio/mpeg"),
        (_OTHER, "application/octet-stream"),
    ],
)
async def test_a_clip_is_sent_with_exactly_this_request(
    connect: Connect, data: bytes, content_type: str
) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await resolve(clock.client.audio.play_clip(data))  # type: ignore[func-returns-value]

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == data
    assert request.headers["content-type"] == content_type
    assert request.headers["content-length"] == str(len(data))
    assert request.headers["authorization"].startswith("Basic ")


async def test_every_kind_of_data_is_sent_as_bytes(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.play_clip(bytearray(_WAV)))
    await resolve(clock.client.audio.play_clip(memoryview(_WAV)))

    assert [request.content for request in handler.requests] == [_WAV, _WAV]


async def test_a_path_is_read_and_a_str_is_a_path(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "ding.wav").write_bytes(_WAV)
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.play_clip(tmp_path / "ding.wav"))
    await resolve(clock.client.audio.play_clip(str(tmp_path / "ding.wav")))

    assert [request.content for request in handler.requests] == [_WAV, _WAV]
    assert [request.headers["content-type"] for request in handler.requests] == [
        "audio/wav"
    ] * 2


async def test_a_str_is_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await resolve(clock.client.audio.play_clip("RIFF....WAVE"))

    assert handler.requests == []


# What is refused before a request is sent.


@pytest.mark.parametrize("data", [b"", bytearray(), memoryview(b"")])
async def test_empty_data_is_refused(connect: Connect, data: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="a clip needs data"):
        await resolve(clock.client.audio.play_clip(data))

    assert handler.requests == []


async def test_an_empty_file_is_refused(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "empty.wav").write_bytes(b"")
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="a clip needs data"):
        await resolve(clock.client.audio.play_clip(tmp_path / "empty.wav"))

    assert handler.requests == []


@pytest.mark.parametrize("source", [None, 5, 1.5, ["a"], {"a": 1}])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="source must be a path or bytes"):
        await resolve(clock.client.audio.play_clip(source))

    assert handler.requests == []


async def test_a_path_of_bytes_is_refused(connect: Connect) -> None:
    class BytesPath:
        def __fspath__(self) -> Any:
            return b"/some/where"

    clock = connect(_Clock())

    with pytest.raises(ValueError, match="source must be a path or bytes"):
        await resolve(clock.client.audio.play_clip(BytesPath()))


@pytest.mark.parametrize("builder_data", [None, "text", 5, ["a"]])
def test_the_builder_refuses_data_that_is_no_bytes(builder_data: Any) -> None:
    with pytest.raises(ValueError, match="data must be bytes"):
        play_clip(builder_data)


async def test_a_message_never_holds_the_source(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError) as caught:
        await resolve(clock.client.audio.play_clip(["SECRET-VALUE-7731"]))  # type: ignore[arg-type]

    assert "SECRET-VALUE-7731" not in str(caught.value)


# The size.


async def test_exactly_2_mib_is_sent(connect: Connect) -> None:
    data = _WAV + bytes(LARGE_LIMIT - len(_WAV))
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.play_clip(data))

    (request,) = handler.requests
    assert len(request.content) == LARGE_LIMIT


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_more_than_2_mib_is_refused_before_it_is_sent(
    connect: Connect, kind: Any
) -> None:
    data = kind(_WAV + bytes(LARGE_LIMIT + 1 - len(_WAV)))
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await resolve(clock.client.audio.play_clip(data))

    assert str(LARGE_LIMIT + 1) in str(caught.value)
    assert handler.requests == []


async def test_a_file_is_read_for_at_most_one_byte_more_than_the_limit(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "big.wav"
    path.write_bytes(_WAV + bytes(LARGE_LIMIT * 2))
    asked: list[int] = []
    original = Path.open

    def recording(self: Path, *args: Any, **kwargs: Any) -> Any:
        file = original(self, *args, **kwargs)
        read = file.read

        def counting(size: int = -1) -> bytes:
            asked.append(size)
            return bytes(read(size))

        file.read = counting
        return file

    monkeypatch.setattr(Path, "open", recording)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await resolve(clock.client.audio.play_clip(path))

    assert asked == [LARGE_LIMIT + 1]
    assert str(LARGE_LIMIT + 1) in str(caught.value)
    assert handler.requests == []


async def test_a_file_of_exactly_2_mib_is_sent(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "limit.wav"
    path.write_bytes(_WAV + bytes(LARGE_LIMIT - len(_WAV)))
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.play_clip(path))

    assert len(handler.requests[0].content) == LARGE_LIMIT


@pytest.mark.parametrize("name", ["missing.wav", "."])
async def test_a_file_that_cannot_be_read_is_passed_on(
    connect: Connect, tmp_path: Path, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    source = tmp_path / name if name != "." else tmp_path

    with pytest.raises(OSError):
        await resolve(clock.client.audio.play_clip(source))

    assert handler.requests == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    folder = tmp_path / "ding.wav"
    folder.mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await resolve(clock.client.audio.play_clip(folder))

    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ding.wav"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await resolve(clock.client.audio.play_clip(folder))

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


# The capability flag.


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [(ESP32_CAPABILITIES, "esp32"), (LINUX_CAPABILITIES, "linux")],
)
async def test_a_clock_without_the_flag_is_not_asked(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(clock.client.audio.play_clip(_WAV))

    assert (caught.value.feature, caught.value.platform) == ("an audio clip", platform)
    assert handler.requests == []


async def test_a_clock_with_the_flag_on_any_platform_is_asked(
    connect: Connect,
) -> None:
    capabilities = {
        **LINUX_CAPABILITIES,
        "audio": {**LINUX_CAPABILITIES["audio"], "clip": True},
    }
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await resolve(clock.client.audio.play_clip(_WAV))

    assert len(handler.requests) == 1


# What the clock answers.


async def test_a_clock_that_cannot_play_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"), ok_answer())
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await resolve(clock.client.audio.play_clip(_WAV))

    assert len(handler.requests) == 1


async def test_a_busy_clock_is_retried_and_then_given_up_on(
    connect: Connect,
) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(retried)

    await resolve(clock.client.audio.play_clip(_WAV))

    assert [request.content for request in retried.requests] == [_WAV, _WAV]
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await resolve(other.client.audio.play_clip(_WAV))
    assert len(busy.requests) == 3


async def test_a_clip_that_the_clock_cannot_play_is_an_invalid_value(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(422, "validationFailed"))
    clock = connect(handler)

    with pytest.raises(InvalidValueError):
        await resolve(clock.client.audio.play_clip(_OTHER))

    assert len(handler.requests) == 1


async def test_a_body_that_the_clock_finds_too_large_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(413, "payloadTooLarge"))
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await resolve(clock.client.audio.play_clip(_WAV))


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [(401, "unauthorized", AuthenticationError), (405, "methodNotAllowed", ApiError)],
)
async def test_other_errors_are_passed_on(
    connect: Connect, status: int, code: str, error: type[Exception]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(error):
        await resolve(clock.client.audio.play_clip(_WAV))


@pytest.mark.parametrize("content", [b"", b"[]", b"{}", b'{"ok":false}'])
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.audio.play_clip(_WAV))
