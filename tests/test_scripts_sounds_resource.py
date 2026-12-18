"""Tests for ``scripts.sounds`` of both clients."""

import asyncio
import errno
import inspect
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncScriptSoundsResource,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
    ScriptSound,
    ScriptSoundList,
    ScriptSoundsResource,
)
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/apps/script/clock/sounds"
_SECRET = "SECRET VALUE 7731"
_DATA = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 4
_LISTED: dict[str, Any] = {
    "files": [
        {"name": "boost.mp3", "size": 834, "sha256": "a" * 64},
        {"name": "ding.mp3", "size": 3, "sha256": "b" * 64},
    ],
    "usedBytes": 950,
    "totalBytes": 8388608,
}


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _list(clock: Driver, name: Any = "clock") -> object:
    return await resolve(clock.client.scripts.sounds.list(name))


async def _upload(
    clock: Driver, name: Any = "clock", source: Any = _DATA, sound: Any = "boost"
) -> object:
    return await resolve(clock.client.scripts.sounds.upload(name, source, sound))


async def _delete(clock: Driver, name: Any = "clock", sound: Any = "boost") -> object:
    return await resolve(clock.client.scripts.sounds.delete(name, sound))


async def _delete_all(clock: Driver, name: Any = "clock") -> object:
    return await resolve(clock.client.scripts.sounds.delete_all(name))


_Call = Callable[[Driver], Awaitable[object]]
_every_call = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_list, "GET", _PATH, id="list"),
        pytest.param(_upload, "POST", _PATH, id="upload"),
        pytest.param(_delete, "DELETE", f"{_PATH}/boost", id="delete"),
        pytest.param(_delete_all, "DELETE", _PATH, id="delete_all"),
    ],
)
_writing_call = pytest.mark.parametrize(
    "call",
    [
        pytest.param(_upload, id="upload"),
        pytest.param(_delete, id="delete"),
        pytest.param(_delete_all, id="delete_all"),
    ],
)


def _answer_for(method: str) -> httpx.Response:
    return httpx.Response(200, json=_LISTED if method == "GET" else {"ok": True})


# The resource.


@pytest.mark.parametrize(
    "name", ["ScriptSoundsResource", "AsyncScriptSoundsResource", "ScriptSoundList"]
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_list_upload_delete_and_delete_all_only() -> None:
    for cls in (ScriptSoundsResource, AsyncScriptSoundsResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"list", "upload", "delete", "delete_all"}


def test_the_signatures_are_the_same_on_both_clients() -> None:
    expected: dict[str, tuple[list[str], Any]] = {
        "list": (["self", "name"], ScriptSoundList),
        "upload": (["self", "name", "source", "sound"], None),
        "delete": (["self", "name", "sound"], None),
        "delete_all": (["self", "name"], None),
    }
    for name, (parameters, result) in expected.items():
        for cls in (ScriptSoundsResource, AsyncScriptSoundsResource):
            signature = inspect.signature(getattr(cls, name), eval_str=True)
            assert list(signature.parameters) == parameters
            assert signature.return_annotation == result
        assert inspect.iscoroutinefunction(getattr(AsyncScriptSoundsResource, name))
        assert not inspect.iscoroutinefunction(getattr(ScriptSoundsResource, name))


def test_the_sound_of_an_upload_is_optional() -> None:
    for cls in (ScriptSoundsResource, AsyncScriptSoundsResource):
        parameter = inspect.signature(cls.upload).parameters["sound"]

        assert parameter.default is None


async def test_the_sounds_are_a_part_of_the_scripts_resource(
    connect: Connect,
) -> None:
    clock = connect()

    assert type(clock.client.scripts.sounds).__name__.endswith("ScriptSoundsResource")


# What is sent.


async def test_a_list_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler, username="admin", password="pass-word")

    result = await _list(clock)

    assert isinstance(result, ScriptSoundList)
    assert result.files == [
        ScriptSound(name="boost.mp3", size=834, sha256="a" * 64),
        ScriptSound(name="ding.mp3", size=3, sha256="b" * 64),
    ]
    assert (result.used_bytes, result.total_bytes) == (950, 8388608)
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == b""
    assert request.headers["Authorization"].startswith("Basic ")


async def test_an_upload_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _upload(clock, "clock", _DATA, "boost-2_x")

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == _PATH.encode()
    content_type = request.headers["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.partition("boundary=")[2]
    assert (
        request.read()
        == (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; '
            'filename="boost-2_x.mp3"\r\n'
            "Content-Type: audio/mpeg\r\n\r\n"
        ).encode()
        + _DATA
        + f"\r\n--{boundary}--\r\n".encode()
    )
    assert request.headers["Authorization"].startswith("Basic ")


async def test_a_delete_of_one_sound_sends_exactly_this_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _delete(clock, "clock", "a" * 32)

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == _PATH.encode() + b"/" + b"a" * 32
    assert request.read() == b""


async def test_a_delete_of_all_sounds_sends_exactly_this_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _delete_all(clock)

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == b""


@_every_call
async def test_no_capabilities_are_read_for_a_call(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    handler = _Clock(_answer_for(method))
    clock = connect(handler)

    await call(clock)

    assert [(r.method, r.url.path) for r in handler.requests] == [(method, path)]


async def test_a_large_upload_has_no_local_limit(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    size = 3 * 1024 * 1024

    await _upload(clock, "clock", b"ID3" + b"\x00" * size, "big")

    (request,) = handler.requests
    assert len(request.read()) > size


@pytest.mark.parametrize("name", ["a", "a" * 32, "AbC-09_x", "-", "_"])
async def test_names_that_match_are_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, name, _DATA, name)
    await _delete(clock, name, name)

    assert handler.requests[0].url.path == f"/api/v1/apps/script/{name}/sounds"
    assert f'filename="{name}.mp3"'.encode() in handler.requests[0].read()
    assert handler.requests[1].url.path == f"/api/v1/apps/script/{name}/sounds/{name}"


@_writing_call
async def test_a_write_has_the_timeout_that_its_kind_needs(
    connect: Connect, call: _Call
) -> None:
    handler = _Clock()
    clock = connect(handler, timeout=3.0, upload_timeout=77.0)

    await call(clock)

    seconds = 77.0 if call is _upload else 3.0
    assert handler.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), seconds
    )


# Where the data comes from.


async def test_a_path_is_read_and_named_by_its_stem(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "boost.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.scripts.sounds.upload("clock", tmp_path / "boost.mp3"))
    await resolve(
        clock.client.scripts.sounds.upload("clock", str(tmp_path / "boost.mp3"))
    )

    for request in handler.requests:
        body = request.read()
        assert b'filename="boost.mp3"' in body
        assert _DATA in body


async def test_a_sound_replaces_the_stem(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "boost.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, "clock", tmp_path / "boost.mp3", "bell")

    assert b'filename="bell.mp3"' in handler.requests[0].read()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_bytes_like_data_is_sent_as_it_is(connect: Connect, kind: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, "clock", kind(_DATA), "boost")

    assert _DATA in handler.requests[0].read()


async def test_data_that_is_changed_afterwards_is_not_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    data = bytearray(_DATA)

    await _upload(clock, "clock", data, "boost")
    data[:3] = b"XXX"

    assert _DATA in handler.requests[0].read()


async def test_a_file_is_read_completely_when_it_is_uploaded(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "boost.mp3"
    path.write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)
    await _upload(clock, "clock", path, None)
    path.write_bytes(b"changed afterwards")

    assert _DATA in handler.requests[0].read()
    # Nothing keeps the file open, so it can be removed at once.
    path.unlink()


async def test_a_str_is_a_path_and_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, "clock", "ID3content", "boost")

    assert handler.requests == []


async def test_a_missing_file_and_a_directory_are_not_sent(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "dir").mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, "clock", tmp_path / "missing.mp3", None)
    with pytest.raises(IsADirectoryError):
        await _upload(clock, "clock", tmp_path / "dir", None)

    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "dir"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _upload(clock, "clock", folder, None)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


def test_the_synchronous_client_reads_without_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "boost.mp3").write_bytes(_DATA)
    called: list[object] = []

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return function(*args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    with awtrixng.AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        client.scripts.sounds.upload("clock", tmp_path / "boost.mp3")

    assert called == []
    assert len(handler.requests) == 1


async def test_the_asynchronous_client_reads_a_file_in_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "boost.mp3"
    path.write_bytes(_DATA)
    called: list[Callable[..., Any]] = []
    real = asyncio.to_thread

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return await real(function, *args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    async with awtrixng.AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        await client.scripts.sounds.upload("clock", path)
        await client.scripts.sounds.upload("clock", _DATA, "boost")

    # Only the path is read, and the read is that of the file.
    assert [function.__name__ for function in called] == ["read_file"]
    assert len(handler.requests) == 2


# What is refused before anything is sent.

_BAD_NAMES: list[Any] = [
    "",
    "a" * 33,
    "a b",
    "a/b",
    "a%2Fb",
    "..",
    "a.b",
    "ä",
    "a\n",
    "active",
    "order",
    _SECRET,
    "../" + _SECRET,
    None,
    5,
    b"clock",
]
_BAD_SOUNDS: list[Any] = [
    "",
    "a" * 33,
    "a b",
    "a/b",
    "..",
    "a.b",
    "ä",
    "boost.mp3",
    "BOOST.MP3",
    ".mp3",
    _SECRET,
    _SECRET + ".mp3",
    5,
    1.5,
    b"boost",
    ["a"],
]


@pytest.mark.parametrize("name", _BAD_NAMES)
async def test_a_refused_name_of_a_script_sends_nothing_and_is_not_held(
    connect: Connect, name: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    for call in (
        _list(clock, name),
        _upload(clock, name),
        _delete(clock, name),
        _delete_all(clock, name),
    ):
        with pytest.raises(ValueError, match="name") as caught:
            await call
        assert type(caught.value) is ValueError
        assert "SECRET" not in str(caught.value)
        assert "7731" not in str(caught.value)

    assert handler.requests == []


@pytest.mark.parametrize("sound", _BAD_SOUNDS)
async def test_a_refused_sound_sends_nothing_and_is_not_held(
    connect: Connect, sound: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    for call in (_upload(clock, "clock", _DATA, sound), _delete(clock, "clock", sound)):
        with pytest.raises(ValueError, match="sound") as caught:
            await call
        assert type(caught.value) is ValueError
        assert "SECRET" not in str(caught.value)
        assert "7731" not in str(caught.value)

    assert handler.requests == []


async def test_bytes_need_a_sound(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    for data in (_DATA, bytearray(_DATA), memoryview(_DATA)):
        with pytest.raises(ValueError, match="a sound is needed"):
            await resolve(clock.client.scripts.sounds.upload("clock", data))

    assert handler.requests == []


@pytest.mark.parametrize(
    "filename", ["bad name.mp3", "x" * 33 + ".mp3", "a.b.mp3", ".mp3", "ä.mp3"]
)
async def test_a_stem_outside_of_the_pattern_is_refused(
    connect: Connect, tmp_path: Path, filename: str
) -> None:
    (tmp_path / filename).write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="sound"):
        await resolve(clock.client.scripts.sounds.upload("clock", tmp_path / filename))

    assert handler.requests == []


async def test_the_script_is_checked_before_the_sound_and_the_sound_before_the_file(
    connect: Connect, tmp_path: Path
) -> None:
    handler = _Clock()
    clock = connect(handler)
    missing = tmp_path / "gone.mp3"

    # The file does not exist, so a read would raise FileNotFoundError.
    with pytest.raises(ValueError, match="name") as script:
        await _upload(clock, "a b", missing, "c d")
    with pytest.raises(ValueError, match=r"no \.mp3 ending") as sound:
        await _upload(clock, "clock", missing, "boost.mp3")

    assert "ending" not in str(script.value)
    assert "ending" in str(sound.value)
    assert handler.requests == []


@pytest.mark.parametrize("sound", [5, 1.5, b"boost", ["a"]])
async def test_a_sound_that_is_no_text_is_refused_for_a_path_as_a_sound(
    connect: Connect, tmp_path: Path, sound: Any
) -> None:
    (tmp_path / "boost.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="sound must be a str or None") as caught:
        await _upload(clock, "clock", tmp_path / "boost.mp3", sound)

    assert type(caught.value) is ValueError
    assert handler.requests == []


@pytest.mark.parametrize("sound", ["a b", "boost.mp3", None])
async def test_no_message_of_a_sound_speaks_of_a_name(
    connect: Connect, sound: Any
) -> None:
    clock = connect(_Clock())

    for call in (
        _upload(clock, "clock", _DATA, sound),
        _upload(clock, "clock", bytearray(_DATA), sound),
        _delete(clock, "clock", sound),
    ):
        with pytest.raises(ValueError, match="sound") as caught:
            await call
        assert "a name" not in str(caught.value)
        assert "name must" not in str(caught.value)


@pytest.mark.parametrize("source", [None, 5, 1.5, ["a"], {"a": 1}])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="source") as caught:
        await _upload(clock, "clock", source, "boost")

    assert type(caught.value) is ValueError
    assert handler.requests == []


async def test_the_path_is_not_in_the_message(connect: Connect, tmp_path: Path) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="sound") as caught:
        await _upload(clock, "clock", tmp_path / _SECRET, "a b")

    assert "SECRET" not in str(caught.value)


# What the clock answers.


def _refused(status: int, code: str, message: str, field: str | None) -> httpx.Response:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if field is not None:
        body["error"]["field"] = field
    return httpx.Response(status, json=body)


@pytest.mark.parametrize(
    ("status", "code", "message", "field", "expected"),
    [
        (400, "invalidName", "invalid name", "name", BadRequestError),
        (400, "badRequest", "no file received", None, BadRequestError),
        (401, "unauthorized", "authentication required", None, AuthenticationError),
        (403, "forbidden", "setup mode", None, ForbiddenError),
        (404, "notFound", "no such script", None, NotFoundError),
        (404, "notFound", "no such MP3", None, NotFoundError),
        (
            413,
            "payloadTooLarge",
            "body exceeds 8388608 bytes",
            None,
            PayloadTooLargeError,
        ),
        (415, "unsupportedMediaType", "expected MP3", None, ApiError),
        (507, "insufficientStorage", "write failed", None, InsufficientStorageError),
    ],
)
@_every_call
async def test_an_error_answer_raises_its_exception_and_is_not_sent_again(
    connect: Connect,
    call: _Call,
    method: str,
    path: str,
    status: int,
    code: str,
    message: str,
    field: str | None,
    expected: type[ApiError],
) -> None:
    handler = _Clock(_refused(status, code, message, field))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await call(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert caught.value.message == message
    assert caught.value.field == field
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_an_answer_without_files_is_not_a_list(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"usedBytes": 1})))

    with pytest.raises(InvalidResponseError):
        await _list(clock)


@_writing_call
async def test_an_answer_without_ok_is_not_valid(connect: Connect, call: _Call) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": False})))

    with pytest.raises(InvalidResponseError):
        await call(clock)


@_every_call
async def test_a_busy_clock_gets_the_same_request_again(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), _answer_for(method))
    clock = connect(retried)

    await call(clock)

    assert len(retried.requests) == 2
    first, second = retried.requests
    assert first.read() == second.read()
    assert first.headers.get("Content-Type") == second.headers.get("Content-Type")
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await call(other)
    assert len(busy.requests) == 3
    assert len({request.read() for request in busy.requests}) == 1


@_every_call
async def test_a_request_that_times_out_is_never_sent_again(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await call(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


async def test_an_upload_does_not_show_the_data_in_an_error(connect: Connect) -> None:
    secret = _SECRET.encode()

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout) as caught:
        await _upload(clock, "clock", b"ID3" + secret, "boost")

    assert "SECRET" not in str(caught.value)
    assert "SECRET" not in repr(caught.value)
