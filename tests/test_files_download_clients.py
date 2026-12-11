"""Tests for ``files.download`` of both clients."""

import gzip
import inspect
import logging
import traceback
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    FilesResource,
    InvalidResponseError,
    NotFoundError,
)
from awtrixng._requests.files import download_file
from tests.clients import Connect, Driver, error_answer, resolve

_SENTINEL = "SECRET-RADIO-URL"
_GIF = b"GIF89a\x01\x00\x01\x00\x00\xff\xfe"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, content=_GIF)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _download(clock: Driver, path: Any = "/ICONS/a.gif") -> object:
    return await resolve(clock.client.files.download(path))


def _refused(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


# The resource.


def test_the_signatures_are_the_same_on_both_clients() -> None:
    sync = inspect.signature(FilesResource.download)
    asynchronous = inspect.signature(awtrixng.AsyncFilesResource.download)

    assert list(sync.parameters) == ["self", "path"]
    assert list(asynchronous.parameters) == ["self", "path"]
    assert sync.return_annotation is bytes
    assert asynchronous.return_annotation is bytes
    assert inspect.iscoroutinefunction(awtrixng.AsyncFilesResource.download)
    assert not inspect.iscoroutinefunction(FilesResource.download)


# What is sent.


async def test_a_download_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _download(clock, "/SCRIPTS/my app/ding.mp3")

    assert result == _GIF
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/SCRIPTS/my%20app/ding.mp3"
    assert request.url.query == b""
    assert request.read() == b""
    assert request.headers["Accept-Encoding"] == "identity"
    assert request.headers["Authorization"].startswith("Basic ")
    assert "Content-Type" not in request.headers


async def test_no_capabilities_are_read_for_a_download(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _download(clock, "/radio.json")

    assert [(r.method, r.url.path) for r in handler.requests] == [
        ("GET", "/radio.json")
    ]


@pytest.mark.parametrize(
    ("path", "sent"),
    [
        ("/ICONS/a?b#c%d.gif", b"/ICONS/a%3Fb%23c%25d.gif"),
        ("/MELODIES/sub/tune.txt", b"/MELODIES/sub/tune.txt"),
        ("/apploop.json", b"/apploop.json"),
    ],
)
async def test_the_path_is_sent_encoded_without_a_query(
    connect: Connect, path: str, sent: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _download(clock, path)

    assert handler.requests[0].url.raw_path == sent


# What is returned.


@pytest.mark.parametrize(
    ("content", "content_type"),
    [
        (_GIF, "image/gif"),
        (b'{"stations":[]}', "application/json"),
        (b'{"stations":[]}', "application/octet-stream"),
        (b"\xff\xfe\x00not text", "text/plain"),
        (b"{", "application/json"),
        (b"", "image/gif"),
        (b"x" * 300_000, "audio/mpeg"),
    ],
)
async def test_the_content_is_returned_as_bytes_whatever_it_is(
    connect: Connect, content: bytes, content_type: str
) -> None:
    clock = connect(
        _Clock(
            httpx.Response(200, content=content, headers={"Content-Type": content_type})
        )
    )

    result = await _download(clock)

    assert type(result) is bytes
    assert result == content


async def test_a_body_without_a_content_type_is_returned(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, content=b"abc")))

    assert await _download(clock) == b"abc"


# What the clock answers.


async def test_a_file_that_does_not_exist_is_not_found(connect: Connect) -> None:
    handler = _Clock(_refused(404, "notFound", "file not found"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _download(clock)

    assert caught.value.code == "notFound"
    assert caught.value.status == 404
    assert len(handler.requests) == 1


async def test_an_unknown_route_is_not_found_as_well(connect: Connect) -> None:
    clock = connect(_Clock(_refused(404, "notFound", "unknown route")))

    with pytest.raises(NotFoundError):
        await _download(clock)


async def test_a_login_that_fails_is_an_authentication_error(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(401, "unauthorized", "authentication required"))
    clock = connect(handler)

    with pytest.raises(AuthenticationError):
        await _download(clock)

    assert len(handler.requests) == 1


# The 403 of the setup mode and the 400 below are documented upstream and were
# not seen on awtrix-linux: the texts of these answers are assumed.


async def test_a_setup_mode_is_forbidden(connect: Connect) -> None:
    clock = connect(_Clock(_refused(403, "forbidden", "not allowed in setup mode")))

    with pytest.raises(awtrixng.ForbiddenError):
        await _download(clock, "/SCRIPTS/a.ax")


async def test_an_invalid_path_is_a_bad_request(connect: Connect) -> None:
    clock = connect(_Clock(_refused(400, "invalidPath", "invalid path")))

    with pytest.raises(BadRequestError) as caught:
        await _download(clock, "/ICONS/a:b.gif")

    assert caught.value.code == "invalidPath"


async def test_a_busy_clock_gets_the_same_request_again(connect: Connect) -> None:
    retried = _Clock(
        error_answer(503, "serviceBusy"), httpx.Response(200, content=_GIF)
    )
    clock = connect(retried)

    assert await _download(clock) == _GIF

    first, second = retried.requests
    assert first.url.raw_path == second.url.raw_path
    assert first.headers["Accept-Encoding"] == second.headers["Accept-Encoding"]
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _download(other)
    assert len(busy.requests) == 3


@pytest.mark.parametrize(
    ("status", "content"), [(304, b""), (500, b"broken"), (201, _GIF)]
)
async def test_any_other_status_is_an_api_error(
    connect: Connect, status: int, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(status, content=content)))

    with pytest.raises(ApiError) as caught:
        await _download(clock)

    assert caught.value.status == status


async def test_a_body_that_cannot_be_decoded_is_an_invalid_answer(
    connect: Connect,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.DecodingError("incorrect header check", request=request)

    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _download(clock)


async def test_a_body_in_a_coding_that_httpx_knows_is_decoded(
    connect: Connect,
) -> None:
    clock = connect(
        _Clock(
            httpx.Response(
                200, content=gzip.compress(_GIF), headers={"Content-Encoding": "gzip"}
            )
        )
    )

    assert await _download(clock) == _GIF


# What is refused before anything is sent.


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/",
        "/ICONS",
        "/ICONS/",
        "/icons/a.gif",
        "/ICONS//a.gif",
        "/ICONS/./a.gif",
        "/ICONS/../a.gif",
        "/ICONS/a..b",
        "/ICONS/a\\b",
        "/ICONS/a\nb",
        "/device.json",
        "/api/v1/files",
        None,
        5,
        b"/ICONS/a.gif",
    ],
)
async def test_a_refused_path_sends_nothing(connect: Connect, path: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _download(clock, path)

    assert handler.requests == []


async def test_a_refusal_never_shows_the_path(connect: Connect) -> None:
    clock = connect(_Clock())

    for path in (
        "/" + _SENTINEL,
        "/ICONS/" + _SENTINEL + "/..",
        "/ICONS/" + _SENTINEL + "/",
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await _download(clock, path)
        assert _SENTINEL not in str(caught.value)
        assert _SENTINEL not in repr(caught.value)


# Secrets.


def _traceback_text(error: BaseException) -> str:
    return "".join(traceback.format_exception(error))


_SECRET_BODY = (
    f'{{"stations":[{{"url":"http://user:{_SENTINEL}@radio.invalid/"}}]}}'.encode()
)


def _garbled(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError(_SECRET_BODY.decode(), request=request)


@pytest.mark.parametrize(
    "status", [404, 500, 200, None], ids=lambda s: str(s or "garbled")
)
async def test_the_content_of_an_answer_is_in_no_error_and_no_log(
    connect: Connect, status: int | None, caplog: pytest.LogCaptureFixture
) -> None:
    handler = (
        _garbled
        if status is None
        else _Clock(httpx.Response(status, content=_SECRET_BODY))
    )
    caplog.set_level(logging.DEBUG)
    clock = connect(handler)
    operation = download_file("/radio.json")

    try:
        result = await _download(clock, "/radio.json")
    except awtrixng.AwtrixError as error:
        for text in (str(error), repr(error), _traceback_text(error)):
            assert _SENTINEL not in text
    else:
        # The one answer that is a success returns the content, and only that.
        assert result == _SECRET_BODY
    assert _SENTINEL not in caplog.text
    assert _SENTINEL not in repr(operation)


async def test_the_content_of_a_good_answer_is_in_no_log(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    clock = connect(_Clock(httpx.Response(200, content=_SECRET_BODY)))

    result = await _download(clock, "/radio.json")

    assert result == _SECRET_BODY
    assert _SENTINEL not in caplog.text
    assert any(record.name == "awtrixng" for record in caplog.records)


async def test_the_path_is_logged_at_debug_level_by_the_library(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock())

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    await _download(clock, "/ICONS/name-of-a-file.gif")

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "GET /ICONS/name-of-a-file.gif answered 200"
    ]
    assert {record.levelno for record in own} == {logging.DEBUG}
