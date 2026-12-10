"""Tests for ``audio.melodies`` of both clients and for its place in the guard."""

import inspect
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AudioMelodiesResource,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    Melody,
    MelodyList,
    NotFoundError,
    NotPersistedError,
    UnavailableError,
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

_PATH = "/api/v1/audio/melodies"
_TEXT = "d=4,o=5,b=100:e,c"
_SECRET = "SECRET VALUE 7731"
_LISTED: dict[str, Any] = {
    "melodies": [
        {
            "name": "doorbell",
            "rtttl": "doorbell:d=4,o=5,b=100:e,c",
            "bytes": 26,
            "notes": 2,
            "durationMs": 1200,
            "valid": True,
        },
        {
            "name": "broken",
            "rtttl": "broken:d=4,o=5,b=100:zz",
            "bytes": 23,
            "notes": 0,
            "durationMs": 0,
            "valid": False,
            "error": "'z' is not a note",
            "index": 17,
        },
    ],
    "usedBytes": 41216,
    "totalBytes": 1048576,
}


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _saved(status: int = 201) -> httpx.Response:
    return httpx.Response(status, json={"ok": True})


def _refused(status: int, code: str, message: str, field: str) -> httpx.Response:
    body = {"error": {"code": code, "message": message, "field": field}}
    return httpx.Response(status, json=body)


async def _list(clock: Driver) -> object:
    return await resolve(clock.client.audio.melodies.list())


async def _save(clock: Driver, name: Any = "doorbell", rtttl: Any = _TEXT) -> object:
    return await resolve(clock.client.audio.melodies.save(name, rtttl))


async def _delete(clock: Driver, name: Any = "doorbell") -> object:
    return await resolve(clock.client.audio.melodies.delete(name))


_Call = Callable[[Driver], Awaitable[object]]
_every_call = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_list, "GET", _PATH, id="list"),
        pytest.param(_save, "PUT", f"{_PATH}/doorbell", id="save"),
        pytest.param(_delete, "DELETE", f"{_PATH}/doorbell", id="delete"),
    ],
)


# The resource.


@pytest.mark.parametrize(
    "name",
    ["AudioMelodiesResource", "AsyncAudioMelodiesResource", "Melody", "MelodyList"],
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resource_has_list_save_and_delete_only() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(AudioMelodiesResource)
        if not name.startswith("_") and callable(member)
    }

    assert methods == {"list", "save", "delete"}


async def test_the_melodies_are_a_part_of_the_audio_resource(connect: Connect) -> None:
    clock = connect()

    assert type(clock.client.audio.melodies).__name__.endswith("AudioMelodiesResource")


# What is sent.


async def test_a_save_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(_saved())
    clock = connect(handler, username="admin", password="pass-word")

    await _save(clock, "door-bell_1", "tune:d=4,o=5,b=100:e,c")

    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/audio/melodies/door-bell_1"
    assert request.read() == b'{"rtttl":"tune:d=4,o=5,b=100:e,c"}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_a_delete_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    result = await _delete(clock, "a" * 24)

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/audio/melodies/" + b"a" * 24
    assert request.read() == b""


async def test_a_list_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=_LISTED))
    clock = connect(handler)

    await _list(clock)

    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/audio/melodies"
    assert request.read() == b""


@_every_call
async def test_no_capabilities_are_read_for_a_call(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    answer = httpx.Response(200, json=_LISTED if method == "GET" else {"ok": True})
    handler = _Clock(answer)
    clock = connect(handler)

    await call(clock)

    assert [(r.method, r.url.path) for r in handler.requests] == [(method, path)]


async def test_a_text_is_sent_as_it_is(connect: Connect) -> None:
    handler = _Clock(_saved())
    clock = connect(handler)
    text = "t:d=4,o=5,b=100:e, \tä€"

    await _save(clock, "x", text)

    expected = json.dumps({"rtttl": text}, separators=(",", ":"), ensure_ascii=False)
    assert handler.requests[0].read() == expected.encode()


@pytest.mark.parametrize("name", ["a", "a" * 24, "AbC-09_x", "-", "_"])
async def test_a_name_that_matches_is_sent(connect: Connect, name: str) -> None:
    handler = _Clock(_saved())
    clock = connect(handler)

    await _save(clock, name)

    assert handler.requests[0].url.path == f"{_PATH}/{name}"


# What is refused before anything is sent.

_BAD_NAMES = [
    "",
    "a" * 25,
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
    _SECRET,
    "../" + _SECRET,
]
_NOT_TEXT: list[Any] = [None, 5, 1.5, True, b"name", ["a"], {"a": 1}]


@pytest.mark.parametrize("name", _BAD_NAMES + _NOT_TEXT)
async def test_a_refused_name_sends_nothing_and_is_not_held(
    connect: Connect, name: Any
) -> None:
    handler = _Clock(_saved())
    clock = connect(handler)

    for call in (_save, _delete):
        with pytest.raises(ValueError, match="name") as caught:
            await call(clock, name)
        assert _SECRET not in str(caught.value)
        assert "7731" not in str(caught.value)

    assert handler.requests == []


@pytest.mark.parametrize("rtttl", [None, 5, 1.5, True, b"d=4:e", ["d=4:e"], {"a": 1}])
async def test_an_rtttl_that_is_no_text_sends_nothing(
    connect: Connect, rtttl: Any
) -> None:
    handler = _Clock(_saved())
    clock = connect(handler)

    with pytest.raises(ValueError, match="rtttl"):
        await _save(clock, rtttl=rtttl)

    assert handler.requests == []


async def test_an_rtttl_with_a_lone_surrogate_sends_nothing(connect: Connect) -> None:
    handler = _Clock(_saved())
    clock = connect(handler)

    with pytest.raises(ValueError, match="rtttl") as caught:
        await _save(clock, rtttl="d=4:e\ud800" + _SECRET)

    assert _SECRET not in str(caught.value)
    assert handler.requests == []


@pytest.mark.parametrize("rtttl", ["", "hello", "x" * 513, "d=4,o=5,b=100:zz"])
async def test_a_text_that_the_clock_must_judge_is_sent(
    connect: Connect, rtttl: str
) -> None:
    handler = _Clock(
        _refused(422, "validationFailed", "expected name:defaults:notes", "rtttl")
    )
    clock = connect(handler)

    with pytest.raises(InvalidValueError) as caught:
        await _save(clock, rtttl=rtttl)

    assert caught.value.field == "rtttl"
    assert len(handler.requests) == 1
    expected = json.dumps({"rtttl": rtttl}, separators=(",", ":"))
    assert handler.requests[0].read() == expected.encode()


# What is returned.


@pytest.mark.parametrize(("status", "is_new"), [(201, True), (200, False)])
async def test_a_save_tells_a_new_melody_from_a_replaced_one(
    connect: Connect, status: int, is_new: bool
) -> None:
    clock = connect(_Clock(_saved(status)))

    result = await _save(clock)

    assert result is is_new


@pytest.mark.parametrize("status", [202, 203, 204, 206, 299])
async def test_another_success_status_is_not_a_valid_answer(
    connect: Connect, status: int
) -> None:
    handler = _Clock(httpx.Response(status, json={"ok": True}))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError, match=str(status)):
        await _save(clock)

    assert len(handler.requests) == 1


@pytest.mark.parametrize("status", [199, 300, 301, 304])
async def test_a_status_outside_of_2xx_is_an_api_error(
    connect: Connect, status: int
) -> None:
    handler = _Clock(httpx.Response(status, json={"ok": True}))
    clock = connect(handler)

    with pytest.raises(ApiError) as caught:
        await _save(clock)

    assert caught.value.status == status
    assert len(handler.requests) == 1


@pytest.mark.parametrize("status", [200, 201])
@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}', b"null"],
)
async def test_a_save_without_ok_is_not_a_valid_answer(
    connect: Connect, status: int, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(status, content=content)))

    with pytest.raises(InvalidResponseError):
        await _save(clock)


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_a_delete_without_ok_is_not_a_valid_answer(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _delete(clock)


async def test_a_delete_with_another_success_status_is_an_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(201, json={"ok": True})))

    with pytest.raises(ApiError) as caught:
        await _delete(clock)

    assert caught.value.status == 201


async def test_the_melodies_are_listed(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=_LISTED)))

    result = await _list(clock)

    assert isinstance(result, MelodyList)
    assert result.used_bytes == 41216
    assert result.total_bytes == 1048576
    good, broken = result.melodies
    assert good == Melody(
        name="doorbell",
        rtttl="doorbell:d=4,o=5,b=100:e,c",
        size_bytes=26,
        notes=2,
        duration_ms=1200,
        valid=True,
    )
    assert broken.valid is False
    assert broken.error == "'z' is not a note"
    assert broken.index == 17


async def test_an_empty_list_is_read(connect: Connect) -> None:
    body = {"melodies": [], "usedBytes": 16, "totalBytes": 8388608}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    result = await _list(clock)

    assert isinstance(result, MelodyList)
    assert result.melodies == []
    assert result.used_bytes == 16


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"{}",
        b'{"usedBytes":1,"totalBytes":2}',
        b'{"melodies":null}',
        b'{"melodies":{}}',
        b'{"melodies":[5]}',
        b'{"melodies":[{"notes":"many"}]}',
        b'{"ok":true}',
    ],
)
async def test_a_list_that_is_no_list_of_melodies_is_not_valid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _list(clock)


async def test_a_secret_in_a_bad_answer_is_not_in_the_error(connect: Connect) -> None:
    content = json.dumps({"melodies": [{"name": 5, "rtttl": _SECRET}]}).encode()
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError) as caught:
        await _list(clock)

    assert _SECRET not in str(caught.value)


# Errors of the clock.


@_every_call
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (409, "nameTaken", ConflictError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_raises_and_is_sent_once(
    connect: Connect,
    call: _Call,
    method: str,
    path: str,
    status: int,
    code: str,
    expected: type[ApiError],
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await call(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert [(r.method, r.url.path) for r in handler.requests] == [(method, path)]
    assert clock.sleeps == []


async def test_a_name_that_is_taken_is_a_conflict_that_is_not_retried(
    connect: Connect,
) -> None:
    body = {"error": {"code": "nameTaken", "message": "name taken"}}
    handler = _Clock(httpx.Response(409, json=body))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _save(clock)

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert caught.value.field is None
    assert len(handler.requests) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("message", "field"),
    [
        ("invalid name", "name"),
        ("must be a string", "rtttl"),
        ("at most 512 characters (at offset 512)", "rtttl"),
        ("'z' is not a note (at offset 17)", "rtttl"),
    ],
)
async def test_a_refused_field_is_named(
    connect: Connect, message: str, field: str
) -> None:
    clock = connect(_Clock(_refused(422, "validationFailed", message, field)))

    with pytest.raises(InvalidValueError) as caught:
        await _save(clock)

    assert caught.value.field == field
    assert message in str(caught.value)


async def test_a_melody_that_is_not_known_is_not_found(connect: Connect) -> None:
    body = {"error": {"code": "notFound", "message": "melody not found"}}
    handler = _Clock(httpx.Response(404, json=body))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _delete(clock, "nosuch")

    assert (caught.value.status, caught.value.code) == (404, "notFound")
    assert len(handler.requests) == 1


async def test_a_store_that_is_full_is_told_from_one_that_is_not_saved(
    connect: Connect,
) -> None:
    full = {"error": {"code": "insufficientStorage", "message": "write failed"}}
    unsaved = {
        "error": {"code": "insufficientStorage", "message": "applied, not saved yet"}
    }
    full_handler = _Clock(httpx.Response(507, json=full))
    unsaved_handler = _Clock(httpx.Response(507, json=unsaved))

    with pytest.raises(InsufficientStorageError) as caught_full:
        await _save(connect(full_handler))
    with pytest.raises(NotPersistedError):
        await _save(connect(unsaved_handler))

    assert type(caught_full.value) is InsufficientStorageError
    assert len(full_handler.requests) == 1
    assert len(unsaved_handler.requests) == 1


@_every_call
async def test_a_busy_clock_is_retried_and_then_given_up_on(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    success = httpx.Response(200, json=_LISTED) if method == "GET" else _saved(200)
    retried = _Clock(error_answer(503, "serviceBusy"), success)
    clock = connect(retried)

    await call(clock)

    assert len(retried.requests) == 2
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await call(other)
    assert len(busy.requests) == 3


@_every_call
async def test_a_clock_that_is_unavailable_is_not_retried(
    connect: Connect, call: _Call, method: str, path: str
) -> None:
    body = {"error": {"code": "unavailable", "message": "no storage"}}
    handler = _Clock(httpx.Response(503, json=body))
    clock = connect(handler)

    with pytest.raises(UnavailableError) as caught:
        await call(clock)

    assert type(caught.value) is UnavailableError
    assert len(handler.requests) == 1
    assert clock.sleeps == []


# The guard of the hardware tests.

_HOST = "http://clock.invalid"
_NAMES = ["doorbell", "a", "A-b_9", "a" * 24, "x" * 40]
_BODIES = [
    None,
    b"",
    b"{}",
    b'{"rtttl":"d=4,o=5,b=100:e,c"}',
    b'{"rtttl":""}',
    b"null",
]
_MELODY_PATHS = [
    "/api/v1/audio/melodies/doorbell",
    "/api/v1/audio/melodies/doorbell/",
    "/API/V1/Audio/Melodies/Doorbell",
    "/api/v1/%61udio/melodies/doorbell",
    "/api/v1/audio/%6delodies/doorbell",
    "/api/v1/audio/melodies/%64oorbell",
    "/api/v1/audio//melodies/doorbell",
    "/api/v1/audio/melodies//doorbell",
    "/api/v1//audio/melodies/doorbell",
    "/api/v1/./audio/melodies/doorbell",
    "/api/v1/audio/x/../melodies/doorbell",
    "/api/v1/audio/melodies/doorbell?x=1",
    "/api/v1/audio%2fmelodies/doorbell",
    "/api/v1/audio/melodies%2fdoorbell",
    "/api/v1/%2561udio/melodies/doorbell",
    "/api/v1/audio/melodies/doorbell/..%2f",
    "/api/v1/audio/melodies",
    "/api/v1/audio/melodies/",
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


def test_the_save_and_the_delete_are_decided_on() -> None:
    (save,) = [route for route in ROUTES if route.feature == "F37"]
    (delete,) = [route for route in ROUTES if route.feature == "F38"]
    (listing,) = [route for route in ROUTES if route.feature == "F36"]

    assert (save.method, save.path) == ("PUT", "/api/v1/audio/melodies/{name}")
    assert (delete.method, delete.path) == ("DELETE", "/api/v1/audio/melodies/{name}")
    assert (listing.method, listing.path) == ("GET", "/api/v1/audio/melodies")
    assert {"F37", "F38"} <= REFUSED_FEATURES
    assert not {"F36", "F37", "F38"} & REVERSIBLE_FEATURES
    assert "F36" not in REFUSED_FEATURES


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _MELODY_PATHS)
def test_saving_and_deleting_a_melody_is_refused_with_every_option(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("name", _NAMES)
def test_saving_and_deleting_any_name_is_refused(
    name: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, f"/api/v1/audio/melodies/{name}", writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("override", ["PUT", "DELETE"])
def test_a_melody_is_refused_with_an_override_header(
    method: str, header: str, override: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(
            method,
            "/api/v1/audio/melodies/doorbell",
            writes=writes,
            content=b'{"rtttl":"d=4:e"}',
            headers={header: override},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/audio/melodies",
        "/api/v1/audio/melodies/",
        "/API/V1/Audio/Melodies",
        "/api/v1/%61udio/melodies",
        "/api/v1/audio/%6delodies",
    ],
)
def test_the_melodies_may_be_read(method: str, path: str, writes: bool) -> None:
    _check(method, path, writes=writes)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("content", [b"x", b"{}", b'{"rtttl":"d=4:e"}'])
def test_a_read_of_the_melodies_with_a_body_is_refused(
    method: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, _PATH, writes=False, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE"])
def test_a_change_of_the_list_itself_is_refused(method: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, _PATH, writes=writes, content=b"{}")


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_cannot_save_or_delete_through_the_guard(
    writes: bool,
) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    with awtrixng.AwtrixClient(
        "clock.invalid",
        transport=SafeTransport(httpx.MockTransport(answer), writes=writes),
    ) as client:
        with pytest.raises(RefusedRequestError):
            client.audio.melodies.save("doorbell", _TEXT)
        with pytest.raises(RefusedRequestError):
            client.audio.melodies.delete("doorbell")
    async with awtrixng.AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes),
    ) as async_client:
        with pytest.raises(RefusedRequestError):
            await async_client.audio.melodies.save("doorbell", _TEXT)
        with pytest.raises(RefusedRequestError):
            await async_client.audio.melodies.delete("doorbell")

    # Nothing reached the transport below, so no byte was sent.
    assert seen == []


@pytest.mark.parametrize("writes", [False, True])
async def test_the_client_lists_the_melodies_through_the_guard(writes: bool) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_LISTED)

    with awtrixng.AwtrixClient(
        "clock.invalid",
        transport=SafeTransport(httpx.MockTransport(answer), writes=writes),
    ) as client:
        sync_result = client.audio.melodies.list()
    async with awtrixng.AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(httpx.MockTransport(answer), writes=writes),
    ) as async_client:
        async_result = await async_client.audio.melodies.list()

    assert sync_result == async_result
    assert [(r.method, r.url.path) for r in seen] == [("GET", _PATH)] * 2
