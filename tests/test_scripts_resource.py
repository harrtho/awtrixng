"""Tests for ``scripts`` of both clients."""

import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from pydantic import JsonValue

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
    ScriptConfig,
    ScriptError,
    ScriptResult,
    ScriptsResource,
    SharedValue,
    UnavailableError,
)
from tests.clients import Connect, Driver, error_answer, resolve

_SECRET = "SECRET-VALUE-7731"
_SOURCE = "class Tiny\n  def draw()\n    clear()\nend\nreturn Tiny()\n"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, text=_SOURCE)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _refused(
    status: int, code: str, message: str, field: str | None = None
) -> httpx.Response:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return httpx.Response(status, json={"error": error})


async def _source(clock: Driver, name: Any = "clock") -> object:
    return await resolve(clock.client.scripts.source(name))


async def _install(clock: Driver, name: Any = "clock", source: Any = _SOURCE) -> Any:
    return await resolve(clock.client.scripts.install(name, source))


def _installed() -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "name": "clock", "error": None})


_CALLS: dict[str, Callable[[Driver], Awaitable[object]]] = {
    "source": _source,
    "install": _install,
}


# The resource.


def test_the_signatures_are_the_same_on_both_clients() -> None:
    expected = {
        "source": (["self", "name"], str),
        "install": (["self", "name", "source"], ScriptResult),
        "update": (["self", "name", "source", "expected_source"], None),
        "config": (["self", "name"], ScriptConfig),
        "update_config": (["self", "name", "changes"], ScriptResult),
        "data": (["self", "name"], dict[str, JsonValue]),
        "update_data": (["self", "name", "changes"], ScriptResult),
        "shared": (["self"], list[SharedValue]),
    }
    for name, (parameters, result) in expected.items():
        for cls in (ScriptsResource, awtrixng.AsyncScriptsResource):
            signature = inspect.signature(getattr(cls, name), eval_str=True)
            assert list(signature.parameters) == parameters
            assert signature.return_annotation == result
        assert inspect.iscoroutinefunction(getattr(awtrixng.AsyncScriptsResource, name))
        assert not inspect.iscoroutinefunction(getattr(ScriptsResource, name))


def test_the_expected_source_of_an_update_is_a_required_keyword() -> None:
    for cls in (ScriptsResource, awtrixng.AsyncScriptsResource):
        parameter = inspect.signature(cls.update).parameters["expected_source"]

        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is inspect.Parameter.empty


def test_the_clients_have_the_resource() -> None:
    sync = awtrixng.AwtrixClient("clock.invalid")
    try:
        assert type(sync.scripts) is ScriptsResource
    finally:
        sync.close()
    asynchronous = awtrixng.AsyncAwtrixClient("clock.invalid")
    assert type(asynchronous.scripts) is awtrixng.AsyncScriptsResource


# What is sent.


async def test_the_source_is_asked_for_with_a_plain_get(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    assert await _source(clock) == _SOURCE

    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/apps/script/clock"
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Accept-Encoding"] == "identity"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_no_capabilities_are_read(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _source(clock)

    assert [r.url.path for r in handler.requests] == ["/api/v1/apps/script/clock"]


# What is returned.


@pytest.mark.parametrize(
    "source",
    [
        _SOURCE,
        "",
        "no newline",
        "a\r\nb\r\n",
        "a\rb",
        "﻿bom",
        "grüße \U0001f600",
        "tab\tnul\x00",
        "   \n",
        '{"ok":true}',
    ],
)
async def test_the_source_is_returned_exactly_as_sent(
    connect: Connect, source: str
) -> None:
    clock = connect(
        _Clock(
            httpx.Response(
                200, content=source.encode(), headers={"Content-Type": "text/plain"}
            )
        )
    )

    result = await _source(clock)

    assert result == source
    assert type(result) is str


async def test_a_source_that_is_no_utf8_is_invalid_and_not_shown(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=_SECRET.encode() + b"\xff\xfe")))

    with pytest.raises(InvalidResponseError) as caught:
        await _source(clock)

    assert _SECRET not in str(caught.value)
    assert _SECRET not in repr(caught.value)


# What the clock answers.


async def test_a_missing_script_is_not_found(connect: Connect) -> None:
    handler = _Clock(_refused(404, "notFound", "no such script"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _source(clock)

    assert caught.value.code == "notFound"
    assert caught.value.message == "no such script"
    assert len(handler.requests) == 1


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (403, "forbidden", ForbiddenError),
        (409, "scriptsOnHost", ConflictError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_raises_its_exception(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code, "reason", "name"))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _source(clock)

    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_login_that_fails_is_an_authentication_error(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(401, "unauthorized", "authentication required"))
    clock = connect(handler)

    with pytest.raises(AuthenticationError):
        await _source(clock)

    assert len(handler.requests) == 1


async def test_a_busy_clock_gets_the_same_request_again(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), httpx.Response(200, text="x"))
    clock = connect(retried)

    assert await _source(clock) == "x"

    first, second = retried.requests
    assert (first.method, first.url, first.content) == (
        second.method,
        second.url,
        second.content,
    )
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _source(other)
    assert len(busy.requests) == 3


async def test_a_request_that_times_out_is_not_sent_again(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _source(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


# What is refused before anything is sent.


_REFUSED_NAMES: list[Any] = [
    *("active", "next", "previous", "order"),
    *("", ".", "..", "a/b", "a b", "ä", "a" * 33, "a\ud800"),
    *(None, 1, b"a", ["a"]),
]


@pytest.mark.parametrize("name", _REFUSED_NAMES)
async def test_a_name_that_is_refused_sends_nothing(
    connect: Connect, name: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _source(clock, name)

    assert handler.requests == []


async def test_a_refusal_never_shows_the_name(connect: Connect) -> None:
    clock = connect(_Clock())

    for bad in (_SECRET + "/x", _SECRET + "\ud800", _SECRET + "a" * 33):
        with pytest.raises(ValueError, match=r".") as caught:
            await _source(clock, bad)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_the_debug_log_of_the_library_holds_the_method_and_the_path_only(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    source = f"-- {_SECRET}\nreturn nil\n"
    clock = connect(_Clock(httpx.Response(200, text=source)))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    await _source(clock, "clock")

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "GET /api/v1/apps/script/clock answered 200"
    ]
    assert _SECRET not in caplog.text


# Installing.


def _installing(*answers: httpx.Response) -> _Clock:
    return _Clock(*(answers or (_installed(),)))


async def test_an_install_sends_exactly_this_request(connect: Connect) -> None:
    handler = _installing()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _install(clock, "clock", "-- \u00e4\r\n")

    assert type(result) is ScriptResult
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/apps/script/clock"
    assert request.read() == "-- \u00e4\r\n".encode()
    assert request.headers["Content-Type"] == "text/plain; charset=utf-8"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_a_script_that_works_returns_a_result_without_error(
    connect: Connect,
) -> None:
    clock = connect(_installing())

    result = await _install(clock)

    assert (result.ok, result.name, result.error) == (True, "clock", None)
    result.raise_for_error()


async def test_a_script_with_an_error_is_returned_and_not_raised(
    connect: Connect,
) -> None:
    answer = httpx.Response(
        200,
        json={
            "ok": True,
            "name": "clock",
            "error": {"message": "attribute_error", "line": 4, "hook": "setup"},
        },
    )
    handler = _installing(answer)
    clock = connect(handler)

    result = await _install(clock)

    assert result.error is not None
    assert (result.error.message, result.error.line, result.error.hook) == (
        "attribute_error",
        4,
        "setup",
    )
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert raised.value.hook == "setup"
    assert len(handler.requests) == 1


async def test_a_body_of_several_mebibytes_is_sent(connect: Connect) -> None:
    handler = _installing()
    clock = connect(handler)
    source = "-" * (9 * 1024 * 1024)

    await _install(clock, "clock", source)

    (request,) = handler.requests
    assert len(request.read()) == len(source)


async def test_no_capabilities_are_read_for_an_install(connect: Connect) -> None:
    handler = _installing()
    clock = connect(handler)

    await _install(clock)

    assert [r.url.path for r in handler.requests] == ["/api/v1/apps/script/clock"]


@pytest.mark.parametrize(
    "content", [b'{"ok":true}', b'{"name":"clock"}', b"{}", b"[]", b"", b"x"]
)
async def test_an_answer_without_ok_and_name_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_installing(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _install(clock)


@pytest.mark.parametrize(
    ("status", "code", "field", "expected"),
    [
        (400, "invalidName", "name", BadRequestError),
        (401, "unauthorized", None, AuthenticationError),
        (403, "forbidden", None, ForbiddenError),
        (409, "scriptsOnHost", None, ConflictError),
        (413, "payloadTooLarge", None, PayloadTooLargeError),
        (422, "validationFailed", "source", InvalidValueError),
        (500, "internalError", None, ApiError),
        (503, "unavailable", None, UnavailableError),
        (507, "insufficientStorage", "name", InsufficientStorageError),
    ],
)
async def test_an_error_answer_raises_its_exception_and_is_not_sent_again(
    connect: Connect,
    status: int,
    code: str,
    field: str | None,
    expected: type[ApiError],
) -> None:
    handler = _installing(_refused(status, code, "reason", field))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _install(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code, caught.value.field) == (
        status,
        code,
        field,
    )
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_type_that_is_not_taken_is_an_api_error(connect: Connect) -> None:
    handler = _installing(httpx.Response(415))
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _install(clock)

    assert type(caught.value) is ApiError
    assert caught.value.status == 415
    assert len(handler.requests) == 1


async def test_a_script_that_is_not_saved_yet_is_not_persisted(
    connect: Connect,
) -> None:
    clock = connect(
        _installing(_refused(507, "insufficientStorage", "the script is not saved yet"))
    )

    with pytest.raises(NotPersistedError):
        await _install(clock)


async def test_a_busy_clock_gets_the_identical_bytes_again(connect: Connect) -> None:
    retried = _installing(error_answer(503, "serviceBusy"), _installed())
    clock = connect(retried)
    source = "-- \u00e4\r\nreturn nil"

    result = await _install(clock, "clock", source)

    assert result.ok is True
    first, second = retried.requests
    assert first.read() == second.read() == source.encode()
    assert (first.method, first.url, dict(first.headers)) == (
        second.method,
        second.url,
        dict(second.headers),
    )
    assert len(clock.sleeps) == 1


async def test_an_install_that_times_out_is_not_sent_again(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _install(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


async def test_an_install_uses_the_normal_timeout_of_the_client(
    connect: Connect,
) -> None:
    seen: list[dict[str, float | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.extensions["timeout"]))
        return _installed()

    clock = connect(handler, timeout=7.0, upload_timeout=99.0)

    await _install(clock)

    assert set(seen[0].values()) == {7.0}


@pytest.mark.parametrize("name", _REFUSED_NAMES)
async def test_an_install_with_a_refused_name_sends_nothing(
    connect: Connect, name: Any
) -> None:
    handler = _installing()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _install(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("source", [None, 1, b"a", ["a"], "a\ud800"])
async def test_an_install_with_a_source_that_is_no_text_sends_nothing(
    connect: Connect, source: Any
) -> None:
    handler = _installing()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _install(clock, "clock", source)

    assert handler.requests == []


async def test_a_refusal_of_an_install_never_shows_the_name_or_the_source(
    connect: Connect,
) -> None:
    clock = connect(_installing())

    for name, source in (
        (_SECRET + "/x", _SOURCE),
        (_SECRET + "\ud800", _SOURCE),
        ("clock", _SECRET + "\ud800"),
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await _install(clock, name, source)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_the_debug_log_of_an_install_holds_neither_the_source_nor_the_answer(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    answer = httpx.Response(
        200, json={"ok": True, "name": "clock", "error": {"message": _SECRET}}
    )
    clock = connect(_installing(answer))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    await _install(clock, "clock", f"-- {_SECRET}\nreturn nil\n")

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "PUT /api/v1/apps/script/clock answered 200"
    ]
    assert _SECRET not in caplog.text


async def test_a_source_that_was_read_can_be_installed_again_as_it_was(
    connect: Connect,
) -> None:
    source = "\ufeff-- \u00e4 \U0001f600\r\nlone\rcr\ttab\x00nul"
    handler = _Clock(httpx.Response(200, content=source.encode()))
    clock = connect(handler)

    read = await _source(clock)
    handler.answers = [_installed()]
    await _install(clock, "clock", read)

    get, put = handler.requests
    assert put.read() == source.encode()
    assert (get.method, put.method) == ("GET", "PUT")
