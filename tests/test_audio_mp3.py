"""Tests for ``audio.mp3`` of both clients and for its place in the guard."""

import asyncio
import errno
import inspect
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AudioMp3Resource,
    ConflictError,
    DeviceBusyError,
    InsufficientStorageError,
    InvalidResponseError,
    Mp3File,
    Mp3List,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
)
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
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
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/audio/mp3"
_SECRET = "SECRET VALUE 7731"
_DATA = b"\xff\xfb\x90\x00" + b"\x00" * 413
_LISTED: dict[str, Any] = {
    "files": [{"name": "ding.mp3", "size": 40118}],
    "scripts": [
        {
            "name": "awtrix-gp",
            "title": "AWTRIX GP",
            "orphan": False,
            "files": [{"name": "boost.mp3", "size": 20411}],
        }
    ],
    "usedBytes": 176128,
    "totalBytes": 13107200,
}


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _list(clock: Driver) -> object:
    return await resolve(clock.client.audio.mp3.list())


async def _upload(clock: Driver, source: Any = _DATA, name: Any = "ding") -> object:
    return await resolve(clock.client.audio.mp3.upload(source, name))


async def _delete(clock: Driver, name: Any = "ding") -> object:
    return await resolve(clock.client.audio.mp3.delete(name))


async def _rename(clock: Driver, old: Any = "ding", new: Any = "bell") -> object:
    return await resolve(clock.client.audio.mp3.rename(old, new))


_Call = Callable[[Driver], Awaitable[object]]
_every_call = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_list, "GET", _PATH, id="list"),
        pytest.param(_upload, "POST", _PATH, id="upload"),
        pytest.param(_delete, "DELETE", f"{_PATH}/ding", id="delete"),
        pytest.param(_rename, "POST", f"{_PATH}/rename", id="rename"),
    ],
)
_writing_call = pytest.mark.parametrize(
    "call",
    [
        pytest.param(_upload, id="upload"),
        pytest.param(_delete, id="delete"),
        pytest.param(_rename, id="rename"),
    ],
)


def _answer_for(method: str, path: str) -> httpx.Response:
    return httpx.Response(200, json=_LISTED if method == "GET" else {"ok": True})


# The resource.


@pytest.mark.parametrize(
    "name",
    ["AudioMp3Resource", "AsyncAudioMp3Resource", "Mp3List", "Mp3File", "Mp3Script"],
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resource_has_list_upload_delete_and_rename_only() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(AudioMp3Resource)
        if not name.startswith("_") and callable(member)
    }

    assert methods == {"list", "upload", "delete", "rename"}


async def test_the_mp3_files_are_a_part_of_the_audio_resource(
    connect: Connect,
) -> None:
    clock = connect()

    assert type(clock.client.audio.mp3).__name__.endswith("AudioMp3Resource")


# What is sent.


async def test_an_upload_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _upload(clock, _DATA, "ding-2_x")

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/audio/mp3"
    content_type = request.headers["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.partition("boundary=")[2]
    assert (
        request.read()
        == (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="ding-2_x.mp3"\r\n'
            "Content-Type: audio/mpeg\r\n\r\n"
        ).encode()
        + _DATA
        + f"\r\n--{boundary}--\r\n".encode()
    )
    assert request.headers["Authorization"].startswith("Basic ")


async def test_a_rename_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _rename(clock, "ding", "bell-2")

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/audio/mp3/rename"
    assert request.read() == b'{"from":"ding","to":"bell-2"}'
    assert request.headers["Content-Type"] == "application/json"


async def test_a_delete_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _delete(clock, "a" * 32)

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/audio/mp3/" + b"a" * 32
    assert request.read() == b""


async def test_a_list_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler)

    result = await _list(clock)

    assert isinstance(result, Mp3List)
    assert result.files == [Mp3File(name="ding.mp3", size=40118)]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/audio/mp3"
    assert request.read() == b""


@_every_call
async def test_no_capabilities_are_read_for_a_call(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    handler = _Clock(_answer_for(method, path))
    clock = connect(handler)

    await call(clock)

    assert [(r.method, r.url.path) for r in handler.requests] == [(method, path)]


async def test_a_large_upload_needs_no_capabilities_and_has_no_local_limit(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    size = 3 * 1024 * 1024

    await _upload(clock, b"\xff" * size)

    (request,) = handler.requests
    assert request.url.path == _PATH
    assert len(request.read()) > size


@pytest.mark.parametrize("name", ["a", "a" * 32, "AbC-09_x", "-", "_"])
async def test_a_name_that_matches_is_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, _DATA, name)
    await _delete(clock, name)

    assert f'filename="{name}.mp3"'.encode() in handler.requests[0].read()
    assert handler.requests[1].url.path == f"{_PATH}/{name}"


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
    (tmp_path / "ding.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.mp3.upload(tmp_path / "ding.mp3"))
    await resolve(clock.client.audio.mp3.upload(str(tmp_path / "ding.mp3")))

    for request in handler.requests:
        body = request.read()
        assert b'filename="ding.mp3"' in body
        assert _DATA in body


async def test_a_name_replaces_the_stem(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "ding.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.mp3.upload(tmp_path / "ding.mp3", "bell"))

    assert b'filename="bell.mp3"' in handler.requests[0].read()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_bytes_like_data_is_sent_as_it_is(connect: Connect, kind: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, kind(_DATA), "ding")

    assert _DATA in handler.requests[0].read()


async def test_a_file_is_read_completely_when_it_is_uploaded(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "ding.mp3"
    path.write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)
    await resolve(clock.client.audio.mp3.upload(path))
    path.write_bytes(b"changed afterwards")

    assert _DATA in handler.requests[0].read()
    # Nothing keeps the file open, so it can be removed at once.
    path.unlink()


async def test_a_str_is_a_path_and_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, "ID3content", "ding")

    assert handler.requests == []


async def test_a_missing_file_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, tmp_path / "missing.mp3", None)

    assert handler.requests == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "ding").mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError):
        await _upload(clock, tmp_path / "ding", None)

    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ding"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _upload(clock, folder, None)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


async def test_a_file_that_cannot_be_read_raises_its_error(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "ding.mp3"
    path.write_bytes(_DATA)
    path.chmod(0)
    handler = _Clock()
    clock = connect(handler)

    try:
        if os.access(path, os.R_OK):
            pytest.skip("the file can be read by this user")
        with pytest.raises(PermissionError):
            await _upload(clock, path, None)
    finally:
        path.chmod(0o600)

    assert handler.requests == []


def test_the_synchronous_client_reads_without_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "ding.mp3").write_bytes(_DATA)
    called: list[object] = []

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return function(*args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    with awtrixng.AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        client.audio.mp3.upload(tmp_path / "ding.mp3")

    assert called == []
    assert len(handler.requests) == 1


async def test_the_asynchronous_client_reads_a_file_in_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "ding.mp3"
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
        await client.audio.mp3.upload(path)
        await client.audio.mp3.upload(_DATA, "ding")

    # Only the path is read, and the read is that of the file.
    assert [function.__name__ for function in called] == ["read_file"]
    assert len(handler.requests) == 2


# What is refused before anything is sent.

_BAD_NAMES = [
    "",
    "a" * 33,
    "a b",
    "a/b",
    "a%2Fb",
    ".",
    "..",
    "a.b",
    "ä",
    "a\n",
    "a\x00",
    "a?x=1",
    "a#b",
    "ding.mp3",
    "DING.MP3",
    ".mp3",
    _SECRET,
    "../" + _SECRET,
    _SECRET + ".mp3",
]
_NOT_TEXT: list[Any] = [None, 5, 1.5, True, b"name", ["a"], {"a": 1}]


@pytest.mark.parametrize("name", _BAD_NAMES + _NOT_TEXT)
async def test_a_refused_name_sends_nothing_and_is_not_held(
    connect: Connect, name: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    calls = [
        _delete(clock, name),
        _rename(clock, name, "bell"),
        _rename(clock, "ding", name),
    ]
    if name is not None:
        calls.append(_upload(clock, _DATA, name))
    for call in calls:
        with pytest.raises(ValueError, match="name") as caught:
            await call
        assert type(caught.value) is ValueError
        assert _SECRET not in str(caught.value)
        assert "7731" not in str(caught.value)

    assert handler.requests == []


async def test_bytes_need_a_name(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    for data in (_DATA, bytearray(_DATA), memoryview(_DATA)):
        with pytest.raises(ValueError, match="a name is needed"):
            await resolve(clock.client.audio.mp3.upload(data))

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

    with pytest.raises(ValueError, match="name"):
        await resolve(clock.client.audio.mp3.upload(tmp_path / filename))

    assert handler.requests == []


@pytest.mark.parametrize("source", ["", ".", "/"])
async def test_a_path_without_a_stem_is_refused(connect: Connect, source: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await resolve(clock.client.audio.mp3.upload(source))

    assert handler.requests == []


async def test_a_name_is_checked_before_a_file_is_read(
    connect: Connect, tmp_path: Path
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The file does not exist, so a read would raise FileNotFoundError.
    with pytest.raises(ValueError, match="name"):
        await resolve(clock.client.audio.mp3.upload(tmp_path / "gone.mp3", "a b"))

    assert handler.requests == []


class _BytesPath:
    def __fspath__(self) -> bytes:
        return b"ding.mp3"


@pytest.mark.parametrize("source", [None, 5, 1.5, ["a"], {"a": 1}, _BytesPath()])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="source") as caught:
        await _upload(clock, source, "ding")

    assert type(caught.value) is ValueError
    assert handler.requests == []


@pytest.mark.parametrize("name", [5, 1.5, True, b"name", ["a"]])
async def test_a_name_that_is_no_text_is_refused_for_a_path(
    connect: Connect, tmp_path: Path, name: Any
) -> None:
    (tmp_path / "ding.mp3").write_bytes(_DATA)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await resolve(clock.client.audio.mp3.upload(tmp_path / "ding.mp3", name))

    assert handler.requests == []


async def test_the_path_is_not_in_the_message(connect: Connect, tmp_path: Path) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="name") as caught:
        await resolve(clock.client.audio.mp3.upload(tmp_path / _SECRET, "a b"))

    assert _SECRET not in str(caught.value)


# What the clock answers.


def _refused(status: int, code: str, message: str, field: str | None) -> httpx.Response:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if field is not None:
        body["error"]["field"] = field
    return httpx.Response(status, json=body)


async def test_an_upload_over_a_melody_is_a_conflict_and_is_not_retried(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(409, "nameTaken", "name taken", None))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _upload(clock)

    assert caught.value.status == 409
    assert caught.value.code == "nameTaken"
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_rename_to_a_taken_name_is_a_conflict(connect: Connect) -> None:
    handler = _Clock(_refused(409, "nameTaken", "name taken", "to"))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _rename(clock)

    assert caught.value.field == "to"
    assert len(handler.requests) == 1


@pytest.mark.parametrize("call", [_delete, _rename])
async def test_an_unknown_file_is_not_found(connect: Connect, call: _Call) -> None:
    handler = _Clock(_refused(404, "notFound", "no such MP3", None))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await call(clock)

    assert caught.value.code == "notFound"
    assert len(handler.requests) == 1


async def test_a_body_that_is_too_large_is_answered_by_the_clock(
    connect: Connect,
) -> None:
    body = _refused(413, "payloadTooLarge", "body exceeds 8388608 bytes", None)
    handler = _Clock(body)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload(clock)

    assert caught.value.status == 413
    assert len(handler.requests) == 1


async def test_data_that_is_no_mp3_is_an_api_error_with_the_status_415(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(415, "unsupportedMediaType", "expected MP3", None))
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _upload(clock, b"garbage")

    assert type(caught.value) is ApiError
    assert caught.value.status == 415
    assert caught.value.code == "unsupportedMediaType"
    assert len(handler.requests) == 1


async def test_a_clock_that_cannot_store_the_file_is_out_of_storage(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(507, "insufficientStorage", "write failed", None))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError):
        await _upload(clock)

    assert len(handler.requests) == 1


@_writing_call
async def test_an_answer_without_ok_is_not_valid(connect: Connect, call: _Call) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": False})))

    with pytest.raises(InvalidResponseError):
        await call(clock)


async def test_an_answer_without_files_is_not_a_list(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"scripts": []})))

    with pytest.raises(InvalidResponseError):
        await _list(clock)


@_writing_call
async def test_a_busy_clock_gets_the_same_request_again(
    connect: Connect, call: _Call
) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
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


async def test_an_upload_that_timed_out_is_not_retried(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _upload(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


async def test_an_upload_does_not_show_the_data_in_an_error(connect: Connect) -> None:
    handler = _Clock(_refused(415, "unsupportedMediaType", "expected MP3", None))
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _upload(clock, _SECRET.encode())

    assert _SECRET not in str(caught.value)
    assert _SECRET not in repr(caught.value)


async def test_an_overwrite_returns_nothing_like_a_new_file(connect: Connect) -> None:
    clock = connect(_Clock())

    assert await _upload(clock) is None
    assert await _upload(clock) is None


# The guard of the hardware tests.

_HOST = "http://clock.invalid"
_BOUNDARY = "BOUNDARY"
_MULTIPART = {"Content-Type": f"multipart/form-data; boundary={_BOUNDARY}"}
_UPLOAD_BODY = (
    (
        f"--{_BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="file"; filename="ding.mp3"\r\n'
        "Content-Type: audio/mpeg\r\n\r\n"
    ).encode()
    + _DATA
    + f"\r\n--{_BOUNDARY}--\r\n".encode()
)
_BODIES = [None, b"", b"{}", b'{"from":"ding","to":"bell"}', _UPLOAD_BODY, b"null"]
_WRITE_PATHS = [
    "/api/v1/audio/mp3",
    "/api/v1/audio/mp3/",
    "/API/V1/Audio/MP3",
    "/api/v1/%61udio/mp3",
    "/api/v1/audio/%6dp3",
    "/api/v1/audio//mp3",
    "/api/v1//audio/mp3",
    "/api/v1/./audio/mp3",
    "/api/v1/audio/x/../mp3",
    "/api/v1/audio/mp3?x=1",
    "/api/v1/audio%2fmp3",
    "/api/v1/audio/mp3/ding",
    "/api/v1/audio/mp3/ding/",
    "/API/V1/Audio/MP3/Ding",
    "/api/v1/audio/mp3/%64ing",
    "/api/v1/audio/mp3//ding",
    "/api/v1/audio/mp3%2fding",
    "/api/v1/audio/mp3/rename",
    "/api/v1/audio/mp3/rename/",
    "/api/v1/audio/mp3/%72ename",
    "/api/v1/audio/mp3/Rename",
]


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


def test_the_mp3_routes_are_decided_on() -> None:
    by_feature = {
        feature: [route for route in ROUTES if route.feature == feature]
        for feature in ("F39", "F40", "F41", "F42")
    }

    assert [(r.method, r.path) for r in by_feature["F39"]] == [("GET", _PATH)]
    assert [(r.method, r.path) for r in by_feature["F40"]] == [("POST", _PATH)]
    assert [(r.method, r.path) for r in by_feature["F41"]] == [
        ("DELETE", f"{_PATH}/{{name}}")
    ]
    assert [(r.method, r.path) for r in by_feature["F42"]] == [
        ("POST", f"{_PATH}/rename")
    ]
    assert {"F40", "F41", "F42"} <= REFUSED_FEATURES
    assert not {"F39", "F40", "F41", "F42"} & REVERSIBLE_FEATURES
    assert "F39" not in REFUSED_FEATURES


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _WRITE_PATHS)
def test_changing_the_mp3_files_is_refused_with_every_option(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", [_PATH, f"{_PATH}/rename", f"{_PATH}/ding"])
def test_a_multipart_upload_is_refused_with_every_option(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check("POST", path, writes=writes, content=_UPLOAD_BODY, headers=_MULTIPART)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("override", ["POST", "DELETE"])
def test_an_mp3_route_is_refused_with_an_override_header(
    header: str, override: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(
            "GET",
            f"{_PATH}/ding",
            writes=writes,
            content=b"{}",
            headers={header: override},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/audio/mp3",
        "/api/v1/audio/mp3/",
        "/API/V1/Audio/MP3",
        "/api/v1/%61udio/mp3",
        "/api/v1/audio/%6dp3",
    ],
)
def test_the_mp3_files_may_be_read(method: str, path: str, writes: bool) -> None:
    _check(method, path, writes=writes)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("content", [b"x", b"{}", _UPLOAD_BODY])
def test_a_read_of_the_mp3_files_with_a_body_is_refused(
    method: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, _PATH, writes=False, content=content)


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_cannot_change_the_mp3_files_through_the_guard(
    writes: bool, tmp_path: Path
) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    (tmp_path / "ding.mp3").write_bytes(_DATA)
    with awtrixng.AwtrixClient(
        "clock.invalid",
        transport=SafeTransport(httpx.MockTransport(answer), writes=writes),
    ) as client:
        with pytest.raises(RefusedRequestError):
            client.audio.mp3.upload(_DATA, "ding")
        with pytest.raises(RefusedRequestError):
            client.audio.mp3.upload(tmp_path / "ding.mp3")
        with pytest.raises(RefusedRequestError):
            client.audio.mp3.delete("ding")
        with pytest.raises(RefusedRequestError):
            client.audio.mp3.rename("ding", "bell")
    async with awtrixng.AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes),
    ) as async_client:
        with pytest.raises(RefusedRequestError):
            await async_client.audio.mp3.upload(_DATA, "ding")
        with pytest.raises(RefusedRequestError):
            await async_client.audio.mp3.upload(tmp_path / "ding.mp3")
        with pytest.raises(RefusedRequestError):
            await async_client.audio.mp3.delete("ding")
        with pytest.raises(RefusedRequestError):
            await async_client.audio.mp3.rename("ding", "bell")

    # Nothing reached the transport below, so no byte was sent.
    assert seen == []


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_lists_the_mp3_files_through_the_guard(writes: bool) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_LISTED)

    with awtrixng.AwtrixClient(
        "clock.invalid",
        transport=SafeTransport(httpx.MockTransport(answer), writes=writes),
    ) as client:
        sync_result = client.audio.mp3.list()
    async with awtrixng.AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes),
    ) as async_client:
        async_result = await async_client.audio.mp3.list()

    assert sync_result == async_result
    assert [(r.method, r.url.path) for r in seen] == [("GET", _PATH)] * 2
