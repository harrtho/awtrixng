"""Tests for ``files`` of both clients."""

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
    AuthenticationError,
    ConflictError,
    DeviceBusyError,
    FileList,
    FilesResource,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
    StoredFile,
)
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/files"
_SECRET = "SECRET VALUE 7731"
_GIF = b"GIF89a\x01\x00\x01\x00"
_LISTED: dict[str, Any] = {
    "files": [{"name": "b.gif", "size": 43}, {"name": "a.gif", "size": 43}],
    "usedBytes": 8609,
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


async def _list(clock: Driver, *arguments: Any) -> object:
    return await resolve(clock.client.files.list(*arguments))


async def _upload(clock: Driver, *arguments: Any) -> object:
    return await resolve(clock.client.files.upload(*arguments))


async def _delete(clock: Driver, path: Any = "/ICONS/a.gif") -> object:
    return await resolve(clock.client.files.delete(path))


async def _upload_gif(clock: Driver) -> object:
    return await _upload(clock, _GIF, "/ICONS", "a.gif")


_Call = Callable[[Driver], Awaitable[object]]
_every_call = pytest.mark.parametrize(
    ("call", "method"),
    [
        pytest.param(_list, "GET", id="list"),
        pytest.param(_upload_gif, "POST", id="upload"),
        pytest.param(_delete, "DELETE", id="delete"),
    ],
)
_writing_call = pytest.mark.parametrize(
    "call",
    [pytest.param(_upload_gif, id="upload"), pytest.param(_delete, id="delete")],
)


def _boundary(request: httpx.Request) -> str:
    content_type = request.headers["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    return content_type.partition("boundary=")[2]


def _multipart(boundary: str, name: str, data: bytes) -> bytes:
    return (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )


# The resource.


@pytest.mark.parametrize("name", ["FilesResource", "AsyncFilesResource"])
def test_the_resources_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resource_has_list_upload_delete_and_download_only() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(FilesResource)
        if not name.startswith("_") and callable(member)
    }

    assert methods == {"list", "upload", "delete", "download"}


def test_the_signatures_are_the_same_on_both_clients() -> None:
    sync = inspect.signature(awtrixng.FilesResource.upload)
    asynchronous = inspect.signature(awtrixng.AsyncFilesResource.upload)

    assert list(sync.parameters) == ["self", "source", "directory", "filename"]
    assert [p.default for p in sync.parameters.values()][2:] == ["/ICONS", None]
    assert {k: v.default for k, v in sync.parameters.items()} == {
        k: v.default for k, v in asynchronous.parameters.items()
    }


async def test_the_files_are_a_resource_of_the_client(connect: Connect) -> None:
    clock = connect()

    assert type(clock.client.files).__name__.endswith("FilesResource")


# What is sent.


async def test_a_list_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler)

    result = await _list(clock, "/MELODIES")

    assert isinstance(result, FileList)
    assert result.files == [
        StoredFile(name="b.gif", size=43),
        StoredFile(name="a.gif", size=43),
    ]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/files?dir=%2FMELODIES"
    assert request.read() == b""


async def test_a_list_without_a_folder_asks_for_the_icons(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler)

    await _list(clock)

    assert handler.requests[0].url.raw_path == b"/api/v1/files?dir=%2FICONS"


async def test_a_folder_is_encoded_in_the_query_and_never_in_the_path(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler)

    await _list(clock, "/a b&dir=/SCRIPTS#x")

    (request,) = handler.requests
    assert request.url.path == _PATH
    assert request.url.params["dir"] == "/a b&dir=/SCRIPTS#x"
    assert list(request.url.params.keys()) == ["dir"]
    assert request.url.fragment == ""


async def test_the_order_of_the_clock_is_kept(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=_LISTED)))

    result = await _list(clock)

    assert isinstance(result, FileList)
    assert [file.name for file in result.files] == ["b.gif", "a.gif"]


async def test_an_upload_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _upload(clock, _GIF, "/ICONS", "a b.gif")

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/files?dir=%2FICONS"
    assert request.read() == _multipart(_boundary(request), "a b.gif", _GIF)
    assert request.headers["Authorization"].startswith("Basic ")


async def test_an_upload_into_the_icons_is_the_default(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, _GIF, "/ICONS", "a.gif")
    await resolve(clock.client.files.upload(_GIF, filename="b.gif"))

    assert [r.url.raw_path for r in handler.requests] == [
        b"/api/v1/files?dir=%2FICONS"
    ] * 2


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES", "/MP3"])
async def test_every_asset_folder_is_sent_as_it_is(
    connect: Connect, folder: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    name = "ding.mp3" if folder == "/MP3" else "x"

    await _upload(clock, _GIF, folder, name)

    assert handler.requests[0].url.params["dir"] == folder


async def test_a_delete_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _delete(clock, "/MP3/ding.mp3")

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/files?path=%2FMP3%2Fding.mp3"
    assert request.read() == b""
    assert "Content-Type" not in request.headers


async def test_a_path_with_a_plus_or_a_space_is_encoded(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _delete(clock, "/ICONS/a+b c.gif")

    (request,) = handler.requests
    assert request.url.params["path"] == "/ICONS/a+b c.gif"
    assert b"%2B" in request.url.raw_path
    assert request.url.path == _PATH


@_every_call
async def test_no_capabilities_are_read_for_a_call(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(
        httpx.Response(200, json=_LISTED if method == "GET" else {"ok": True})
    )
    clock = connect(handler)

    await call(clock)

    assert [(r.method, r.url.path) for r in handler.requests] == [(method, _PATH)]


async def test_a_large_upload_has_no_local_limit(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    size = 3 * 1024 * 1024

    await _upload(clock, b"\xff" * size, "/ICONS", "a.gif")

    (request,) = handler.requests
    assert len(request.read()) > size


@_writing_call
async def test_a_write_has_the_timeout_that_its_kind_needs(
    connect: Connect, call: _Call
) -> None:
    handler = _Clock()
    clock = connect(handler, timeout=3.0, upload_timeout=77.0)

    await call(clock)

    seconds = 77.0 if call is _upload_gif else 3.0
    assert handler.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), seconds
    )


# Where the data comes from.


async def test_a_path_is_read_and_named_by_its_name(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "a.gif").write_bytes(_GIF)
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, tmp_path / "a.gif")
    await _upload(clock, str(tmp_path / "a.gif"), "/PALETTES")

    first, second = handler.requests
    assert first.read() == _multipart(_boundary(first), "a.gif", _GIF)
    assert second.url.params["dir"] == "/PALETTES"
    assert b'filename="a.gif"' in second.read()


async def test_a_filename_replaces_the_name_of_the_path(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "a.gif").write_bytes(_GIF)
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, tmp_path / "a.gif", "/ICONS", "b.gif")

    assert b'filename="b.gif"' in handler.requests[0].read()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_bytes_like_data_is_sent_as_it_is(connect: Connect, kind: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _upload(clock, kind(_GIF), "/ICONS", "a.gif")

    assert _GIF in handler.requests[0].read()


async def test_a_file_is_read_completely_when_it_is_uploaded(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "a.gif"
    path.write_bytes(_GIF)
    handler = _Clock()
    clock = connect(handler)
    await _upload(clock, path)
    path.write_bytes(b"changed afterwards")

    assert _GIF in handler.requests[0].read()
    # Nothing keeps the file open, so it can be removed at once.
    path.unlink()


async def test_a_str_is_a_path_and_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, "GIF89a-content", "/ICONS", "a.gif")

    assert handler.requests == []


async def test_a_missing_file_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _upload(clock, tmp_path / "missing.gif")

    assert handler.requests == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "ding.gif").mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError):
        await _upload(clock, tmp_path / "ding.gif")

    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ding.gif"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _upload(clock, folder)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


async def test_a_file_that_cannot_be_read_raises_its_error(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "a.gif"
    path.write_bytes(_GIF)
    path.chmod(0)
    handler = _Clock()
    clock = connect(handler)

    try:
        if os.access(path, os.R_OK):
            pytest.skip("the file can be read by this user")
        with pytest.raises(PermissionError):
            await _upload(clock, path)
    finally:
        path.chmod(0o600)

    assert handler.requests == []


def test_the_synchronous_client_reads_without_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.gif").write_bytes(_GIF)
    called: list[object] = []

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return function(*args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    with awtrixng.AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        client.files.upload(tmp_path / "a.gif")

    assert called == []
    assert len(handler.requests) == 1


async def test_the_asynchronous_client_reads_a_file_in_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.gif"
    path.write_bytes(_GIF)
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
        await client.files.upload(path)
        await client.files.upload(_GIF, filename="a.gif")

    # Only the path is read, and the read is that of the file.
    assert [function.__name__ for function in called] == ["read_file"]
    assert len(handler.requests) == 2


# What is refused before anything is sent.

_BAD_FOLDERS = ["", "/", "ICONS", "/icons", "/ICONS/", "/ICONS/sub", "/SCRIPTS", None]
_BAD_NAMES = ["", ".", "..", "/a.gif", "a/b.gif", "a\\b.gif", 'a".gif', "a\x00.gif"]


@pytest.mark.parametrize("folder", _BAD_FOLDERS)
async def test_an_upload_to_another_folder_is_refused(
    connect: Connect, folder: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"a folder"):
        await _upload(clock, _GIF, folder, "a.gif")

    assert handler.requests == []


@pytest.mark.parametrize("name", _BAD_NAMES)
async def test_a_name_that_cannot_be_sent_is_refused(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"a file name"):
        await _upload(clock, _GIF, "/ICONS", name)

    assert handler.requests == []


@pytest.mark.parametrize("name", ["ding", "ding.MP3", "d ing.mp3", "x" * 33 + ".mp3"])
async def test_a_name_in_the_mp3_folder_follows_the_pattern(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"/MP3"):
        await _upload(clock, _GIF, "/MP3", name)

    assert handler.requests == []


async def test_bytes_need_a_filename(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    for kind in (bytes, bytearray, memoryview):
        with pytest.raises(ValueError, match=r"filename is needed"):
            await _upload(clock, kind(_GIF))

    assert handler.requests == []


@pytest.mark.parametrize("filename", [1, b"a.gif", ["a.gif"]])
async def test_a_filename_that_is_no_text_is_refused(
    connect: Connect, filename: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"filename must be a str"):
        await _upload(clock, _GIF, "/ICONS", filename)

    assert handler.requests == []


@pytest.mark.parametrize("source", [5, None, 1.5, ["a.gif"], object()])
async def test_a_source_of_another_type_is_refused(
    connect: Connect, source: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"source must be"):
        await _upload(clock, source, "/ICONS", "a.gif")

    assert handler.requests == []


async def test_a_path_like_object_of_bytes_is_refused(connect: Connect) -> None:
    class BytesPath:
        def __fspath__(self) -> bytes:
            return b"a.gif"

    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"source must be"):
        await _upload(clock, BytesPath(), "/ICONS")

    assert handler.requests == []


@pytest.mark.parametrize("path", ["", "/", "..", "."])
async def test_a_path_without_a_name_is_refused_for_a_file(
    connect: Connect, path: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"a file name"):
        await _upload(clock, path, "/ICONS")

    assert handler.requests == []


async def test_a_name_is_checked_before_the_file_is_read(
    connect: Connect, tmp_path: Path
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The file is missing, but the name decides first.
    with pytest.raises(ValueError, match=r"a file name"):
        await _upload(clock, tmp_path / "missing.gif", "/ICONS", "a/b")
    with pytest.raises(ValueError, match=r"/MP3"):
        await _upload(clock, tmp_path / "missing.gif", "/MP3")
    with pytest.raises(ValueError, match=r"a folder"):
        await _upload(clock, tmp_path / "missing.gif", "/SCRIPTS", "a.gif")

    assert handler.requests == []


@pytest.mark.parametrize("folder", [1, b"/ICONS", [], {}])
async def test_a_folder_that_is_no_text_is_refused_for_a_list(
    connect: Connect, folder: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"a folder must be a str"):
        await _list(clock, folder)

    assert handler.requests == []


@pytest.mark.parametrize("folder", ["/a\n", "/a\\b", "/a/../b", "..", "/\ud800"])
async def test_a_folder_that_cannot_be_a_path_is_refused_for_a_list(
    connect: Connect, folder: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"a folder"):
        await _list(clock, folder)

    assert handler.requests == []


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/",
        "a.gif",
        "/ICONS",
        "/ICONS/",
        "/ICONS/../a",
        "/SCRIPTS/a",
        "/MP3/ding",
        5,
    ],
)
async def test_a_path_that_is_not_a_file_of_an_asset_folder_is_refused(
    connect: Connect, path: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _delete(clock, path)

    assert handler.requests == []


async def test_no_refusal_shows_a_value(connect: Connect, tmp_path: Path) -> None:
    clock = connect(_Clock())
    secret_path = tmp_path / (_SECRET + "-missing")
    attempts: list[Callable[[], Awaitable[object]]] = [
        lambda: _upload(clock, _SECRET.encode(), "/" + _SECRET, "a.gif"),
        lambda: _upload(clock, _SECRET.encode(), "/ICONS", _SECRET + "/a"),
        lambda: _upload(clock, _SECRET.encode(), "/MP3", _SECRET),
        lambda: _upload(clock, _SECRET.encode()),
        lambda: _upload(clock, 5, "/ICONS", _SECRET + ".gif"),
        lambda: _upload(clock, secret_path, "/ICONS", _SECRET + "\\"),
        lambda: _list(clock, "/" + _SECRET + "\\"),
        lambda: _list(clock, "/" + _SECRET + "/.."),
        lambda: _delete(clock, "/" + _SECRET),
        lambda: _delete(clock, "/ICONS/" + _SECRET + "/x"),
    ]

    for attempt in attempts:
        with pytest.raises(ValueError, match=r".") as caught:
            await attempt()
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


# What the clock answers.


def _refused(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


async def test_an_empty_folder_is_an_empty_list(connect: Connect) -> None:
    clock = connect(
        _Clock(httpx.Response(200, json={"files": [], "usedBytes": 1, "totalBytes": 2}))
    )

    result = await _list(clock, "/NOPE")

    assert isinstance(result, FileList)
    assert result.files == []


async def test_an_invalid_path_is_a_bad_request(connect: Connect) -> None:
    clock = connect(_Clock(_refused(400, "invalidPath", "invalid path")))

    with pytest.raises(awtrixng.BadRequestError) as caught:
        await _list(clock, "/a:b")

    assert caught.value.code == "invalidPath"


async def test_an_invalid_name_is_a_bad_request(connect: Connect) -> None:
    clock = connect(_Clock(_refused(400, "invalidName", "invalid file name")))

    with pytest.raises(awtrixng.BadRequestError) as caught:
        await _upload(clock, _GIF, "/ICONS", "a:b.gif")

    assert caught.value.code == "invalidName"


async def test_an_upload_over_a_name_that_is_taken_is_a_conflict(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(409, "nameTaken", "name taken"))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _upload_gif(clock)

    assert caught.value.code == "nameTaken"
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_file_that_does_not_exist_is_not_found(connect: Connect) -> None:
    handler = _Clock(_refused(404, "notFound", "file not found"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _delete(clock)

    assert caught.value.code == "notFound"
    assert len(handler.requests) == 1


async def test_a_body_that_is_too_large_is_answered_by_the_clock(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(413, "payloadTooLarge", "body exceeds 8388608 bytes"))
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload_gif(clock)

    assert caught.value.status == 413
    assert len(handler.requests) == 1


async def test_content_that_does_not_fit_is_an_api_error_with_the_status_415(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(415, "unsupportedMediaType", "expected GIF or JPEG"))
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _upload_gif(clock)

    assert type(caught.value) is ApiError
    assert caught.value.status == 415
    assert len(handler.requests) == 1


async def test_a_clock_that_cannot_store_the_file_is_out_of_storage(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_refused(507, "insufficientStorage", "write failed")))

    with pytest.raises(InsufficientStorageError):
        await _upload_gif(clock)


@_every_call
async def test_a_login_that_fails_is_an_authentication_error(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(_refused(401, "unauthorized", "authentication required"))
    clock = connect(handler)

    with pytest.raises(AuthenticationError):
        await call(clock)

    assert len(handler.requests) == 1


@_every_call
async def test_a_setup_mode_is_forbidden(
    connect: Connect, call: _Call, method: str
) -> None:
    clock = connect(_Clock(_refused(403, "forbidden", "not allowed in setup mode")))

    with pytest.raises(awtrixng.ForbiddenError):
        await call(clock)


@_writing_call
async def test_an_answer_without_ok_is_not_valid(connect: Connect, call: _Call) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": False})))

    with pytest.raises(InvalidResponseError):
        await call(clock)


async def test_an_answer_without_files_is_not_a_list(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"usedBytes": 1})))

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
    assert first.url.raw_path == second.url.raw_path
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
        await _upload_gif(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


async def test_an_upload_does_not_show_the_data_in_an_error(connect: Connect) -> None:
    clock = connect(
        _Clock(_refused(415, "unsupportedMediaType", "expected GIF or JPEG"))
    )

    with pytest.raises(ApiError) as caught:
        await _upload(clock, _SECRET.encode(), "/ICONS", "a.gif")

    assert _SECRET not in str(caught.value)
    assert _SECRET not in repr(caught.value)


async def test_an_overwrite_returns_nothing_like_a_new_file(connect: Connect) -> None:
    clock = connect(_Clock())

    assert await _upload_gif(clock) is None
    assert await _upload_gif(clock) is None
