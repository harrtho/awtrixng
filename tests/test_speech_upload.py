"""Tests for ``speech.upload_voice`` of both clients."""

import asyncio
import ctypes
import errno
import inspect
from pathlib import Path
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AsyncSpeechResource,
    BadRequestError,
    DeviceBusyError,
    InsufficientStorageError,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
    SpeechResource,
    SpeechVoice,
    UnsupportedFeatureError,
)
from awtrixng._multipart import encode_multipart
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng._requests.speech import upload_speech_voice
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/speech/voice"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-8841-up"
_PACK = b"ATTS-PACK" + bytes(range(256)) * 4
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_STORED: dict[str, Any] = {
    "name": "example",
    "language": "en",
    "version": "2",
    "bytes": len(_PACK),
    "uploaded": True,
    "maxBytes": 2000000,
}


class _Clock:
    """A handler that answers the capabilities and then every request in turn."""

    def __init__(
        self,
        *answers: httpx.Response,
        capabilities: dict[str, Any] = TC002_CAPABILITIES,
    ) -> None:
        self.answers = list(answers) or [httpx.Response(200, json=_STORED)]
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        request.read()
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _upload(clock: Driver, source: Any) -> SpeechVoice:
    return await resolve(clock.client.speech.upload_voice(source))


def test_upload_voice_takes_a_source_and_returns_the_voice() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        signature = inspect.signature(cls.upload_voice, eval_str=True)

        assert list(signature.parameters) == ["self", "source"]
        assert signature.return_annotation is SpeechVoice


def test_upload_voice_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SpeechResource.upload_voice)
    assert inspect.iscoroutinefunction(AsyncSpeechResource.upload_voice)


def test_the_source_type_is_not_exported_as_a_class() -> None:
    assert "SpeechSource" not in awtrixng.__all__


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (SpeechResource, AsyncSpeechResource):
        doc = cls.upload_voice.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "upstream description" in doc
        assert "TC002" in doc
        assert "never retried" in doc
        assert "memory" in doc


# What is sent.


async def test_the_pack_is_sent_as_a_multipart_form_with_the_field_voice(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    voice = await _upload(clock, _PACK)

    assert isinstance(voice, SpeechVoice)
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.headers["content-type"].startswith("multipart/form-data; boundary=")
    assert request.headers["authorization"].startswith("Basic ")
    assert not any(name.startswith("x-awtrix-") for name in request.headers)
    assert "origin" not in request.headers
    boundary = request.headers["content-type"].partition("boundary=")[2].encode()
    head = (
        b"--"
        + boundary
        + b'\r\nContent-Disposition: form-data; name="voice"; filename="voice.atts"'
        + b"\r\nContent-Type: application/octet-stream\r\n\r\n"
    )
    assert request.content == head + _PACK + b"\r\n--" + boundary + b"--\r\n"


async def test_the_content_of_the_pack_is_sent_unchanged(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    data = bytes(range(256)) * 8 + b"\r\n--\r\n\x00\xff"

    await _upload(clock, data)

    assert data in handler.requests[0].content


async def test_the_answer_is_the_voice_that_the_clock_describes(
    connect: Connect,
) -> None:
    clock = connect(_Clock())

    voice = await _upload(clock, _PACK)

    assert voice.name == "example"
    assert voice.version == "2"
    assert voice.size_bytes == len(_PACK)
    assert voice.uploaded is True


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_every_kind_of_data_is_sent_as_bytes(connect: Connect, kind: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, kind(_PACK))

    assert _PACK in handler.requests[0].content


async def test_a_path_is_read_and_a_str_is_a_path(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "voice.atts").write_bytes(_PACK)
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, tmp_path / "voice.atts")
    await _upload(clock, str(tmp_path / "voice.atts"))

    for request in handler.requests:
        assert _PACK in request.content
        assert b'filename="voice.atts"' in request.content


async def test_the_name_of_the_file_is_not_the_name_that_is_sent(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "other-name.bin").write_bytes(_PACK)
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, tmp_path / "other-name.bin")

    assert b'filename="voice.atts"' in handler.requests[0].content
    assert b"other-name" not in handler.requests[0].content


async def test_a_file_is_closed_after_it_was_read(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "voice.atts"
    path.write_bytes(_PACK)
    clock = connect(_Clock())
    await _upload(clock, path)

    path.write_bytes(b"changed afterwards")
    path.unlink()


async def test_a_str_is_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, "ATTS-PACK-content")

    assert handler.requests == []


# What is refused before a request is sent.


@pytest.mark.parametrize("data", [b"", bytearray(), memoryview(b"")])
async def test_empty_data_is_refused(connect: Connect, data: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="a voice pack needs data"):
        await _upload(clock, data)

    assert handler.requests == []


async def test_an_empty_file_is_refused(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "empty.atts").write_bytes(b"")
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="a voice pack needs data"):
        await _upload(clock, tmp_path / "empty.atts")

    assert handler.requests == []


@pytest.mark.parametrize("source", [None, 5, 1.5, ["a"], {"a": 1}])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="source must be a path or bytes"):
        await _upload(clock, source)

    assert handler.requests == []


async def test_a_path_of_bytes_is_refused(connect: Connect) -> None:
    class BytesPath:
        def __fspath__(self) -> Any:
            return b"/some/where"

    clock = connect(_Clock())

    with pytest.raises(ValueError, match="source must be a path or bytes"):
        await _upload(clock, BytesPath())


async def test_a_message_never_holds_the_source(
    connect: Connect, tmp_path: Path
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError) as caught:
        await _upload(clock, [_MARK])
    with pytest.raises(FileNotFoundError) as missing:
        await _upload(clock, tmp_path / f"{_MARK}.atts")

    assert _MARK not in str(caught.value)
    # The message is the one of the system for the path that was given, and the
    # library adds nothing to it.
    missing_path = tmp_path / f"{_MARK}.atts"
    assert str(missing.value) == (
        f"[Errno 2] No such file or directory: {str(missing_path)!r}"
    )
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("name", ["missing.atts", "."])
async def test_a_file_that_cannot_be_read_is_passed_on(
    connect: Connect, tmp_path: Path, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    source = tmp_path / name if name != "." else tmp_path

    with pytest.raises(OSError):
        await _upload(clock, source)

    assert handler.requests == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    folder = tmp_path / "voice.atts"
    folder.mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _upload(clock, folder)

    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "voice.atts"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _upload(clock, folder)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


async def test_a_memoryview_that_is_not_one_dimensional_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    flat = memoryview(bytes(6))
    for view in (memoryview(ctypes.c_ubyte(1)), flat.cast("B", shape=[2, 3])):
        with pytest.raises(ValueError) as caught:
            await _upload(clock, view)

        assert "one-dimensional" in str(caught.value)

    assert handler.requests == []


async def test_a_path_is_read_in_a_thread_by_the_async_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "voice.atts").write_bytes(_PACK)
    calls: list[str] = []
    original = asyncio.to_thread

    async def recording(function: Any, /, *args: Any, **kwargs: Any) -> Any:
        calls.append(getattr(function, "__name__", ""))
        return await original(function, *args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", recording)
    handler = _Clock()
    transport = httpx.MockTransport(handler)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        await client.speech.upload_voice(tmp_path / "voice.atts")
        await client.speech.upload_voice(_PACK)

    # Only the read of the file goes to a thread, and bytes never do.
    assert calls == ["_read_clip_file"]
    assert _PACK in handler.requests[0].content


# The size.


def _framing() -> int:
    operation = upload_speech_voice(b"x")
    return len(encode_multipart(operation.files)[0]) - 1


async def test_a_body_of_exactly_two_mib_with_its_framing_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, bytes(LARGE_LIMIT - _framing()))

    (request,) = handler.requests
    assert len(request.content) == LARGE_LIMIT


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_one_byte_more_is_refused_before_the_pack_is_sent(
    connect: Connect, kind: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload(clock, kind(bytes(LARGE_LIMIT - _framing() + 1)))

    assert str(LARGE_LIMIT + 1) in str(caught.value)
    assert handler.requests == []
    assert handler.paths == [_CAPABILITIES]


async def test_a_pack_of_the_limit_of_the_clock_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, bytes(2000000))

    assert len(handler.requests[0].content) < LARGE_LIMIT


async def test_a_file_is_read_for_at_most_one_byte_more_than_the_limit(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "big.atts"
    path.write_bytes(bytes(3 * 1024 * 1024))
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

    with pytest.raises(PayloadTooLargeError):
        await _upload(clock, path)

    assert asked == [LARGE_LIMIT + 1]
    assert handler.requests == []


# The clock.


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
        await _upload(clock, _PACK)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "a speech voice"
    assert caught.value.platform == platform


async def test_a_clock_of_a_platform_that_is_not_known_is_asked(
    connect: Connect,
) -> None:
    capabilities = {**TC002_CAPABILITIES, "platform": {"id": "newplatform"}}
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _upload(clock, _PACK)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_capabilities_are_read_once(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, _PACK)
    await _upload(clock, _PACK)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_busy_clock_gets_the_same_bytes_again(connect: Connect) -> None:
    handler = _Clock(
        error_answer(503, "serviceBusy"), httpx.Response(200, json=_STORED)
    )
    clock = connect(handler)

    voice = await _upload(clock, _PACK)

    assert voice.uploaded is True
    assert len(handler.requests) == 2
    assert handler.requests[0].content == handler.requests[1].content
    assert (
        handler.requests[0].headers["content-type"]
        == handler.requests[1].headers["content-type"]
    )
    assert len(clock.sleeps) == 1


async def test_a_clock_that_stays_busy_raises_device_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _upload(clock, _PACK)

    assert len(handler.requests) == 3


async def test_the_upload_has_the_timeout_of_an_upload(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, timeout=3.0, upload_timeout=77.0)

    await _upload(clock, _PACK)

    assert handler.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), 77.0
    )


async def test_a_request_that_times_out_is_not_retried(connect: Connect) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        sent.append(request)
        raise httpx.ReadTimeout("timed out", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _upload(clock, _PACK)

    assert len(sent) == 1


async def test_a_pack_that_the_clock_cannot_read_is_a_bad_request_with_its_message(
    connect: Connect,
) -> None:
    body = {"error": {"code": "validationFailed", "message": "pack.info: not JSON"}}
    clock = connect(_Clock(httpx.Response(400, json=body)))

    with pytest.raises(BadRequestError) as caught:
        await _upload(clock, _PACK)

    assert caught.value.status == 400
    assert caught.value.code == "validationFailed"
    assert "pack.info: not JSON" in str(caught.value)


async def test_a_body_that_is_too_large_for_the_clock_is_refused(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(413, "payloadTooLarge")))

    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload(clock, _PACK)

    assert caught.value.status == 413


async def test_a_clock_without_room_raises_insufficient_storage(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(507, "insufficientStorage")))

    with pytest.raises(InsufficientStorageError) as caught:
        await _upload(clock, _PACK)

    assert caught.value.status == 507


async def test_a_failure_of_the_clock_is_an_api_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(500, "internalError")))

    with pytest.raises(ApiError) as caught:
        await _upload(clock, _PACK)

    assert caught.value.status == 500
    assert not isinstance(caught.value, NotFoundError)


async def test_a_404_on_a_tc002_is_a_not_found_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _upload(clock, _PACK)
