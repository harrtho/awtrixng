"""Tests for ``icons`` of both clients."""

import inspect
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    IconOrigin,
    IconsResource,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
)
from tests.clients import Connect, Driver, error_answer, resolve

_HUB = "https://icons.example.org/icons/"
_SHA = "0123456789abcdef" * 4
_SECRET = "SECRET-VALUE-7731"
_ORIGIN = {"name": "mail.gif", "hub": _HUB, "slug": "mail", "sha256": _SHA}


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, json={"ok": True})]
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


async def _rename(clock: Driver, old: Any = "a.gif", new: Any = "b.gif") -> object:
    return await resolve(clock.client.icons.rename(old, new))


async def _origins(clock: Driver) -> object:
    return await resolve(clock.client.icons.origins())


async def _set(clock: Driver, **changes: Any) -> object:
    values = {"name": "mail.gif", "hub": _HUB, "slug": "mail", "sha256": _SHA}
    return await resolve(clock.client.icons.set_origin(**{**values, **changes}))


async def _delete(clock: Driver, name: Any = "mail.gif") -> object:
    return await resolve(clock.client.icons.delete_origin(name))


# One call of each method, to run the checks of the answers over them.
_CALLS: dict[str, Callable[[Driver], Awaitable[object]]] = {
    "rename": _rename,
    "set_origin": _set,
    "delete_origin": _delete,
}
_ALL_CALLS: dict[str, Callable[[Driver], Awaitable[object]]] = {
    **_CALLS,
    "origins": _origins,
}


# The resource.


def test_the_signatures_are_the_same_on_both_clients() -> None:
    expected = {
        "rename": (["self", "old", "new"], None),
        "origins": (["self"], list[IconOrigin]),
        "set_origin": (["self", "name", "hub", "slug", "sha256"], None),
        "delete_origin": (["self", "name"], None),
    }
    for name, (parameters, result) in expected.items():
        for cls in (IconsResource, awtrixng.AsyncIconsResource):
            signature = inspect.signature(getattr(cls, name), eval_str=True)
            assert list(signature.parameters) == parameters
            assert signature.return_annotation == result
        assert inspect.iscoroutinefunction(getattr(awtrixng.AsyncIconsResource, name))
        assert not inspect.iscoroutinefunction(getattr(IconsResource, name))


def test_the_clients_have_the_resource() -> None:
    sync = awtrixng.AwtrixClient("clock.invalid")
    try:
        assert type(sync.icons) is IconsResource
    finally:
        sync.close()


# What is sent.


async def test_a_rename_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    assert await _rename(clock, "old.gif", "new.gif") is None

    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/icons/rename"
    assert request.read() == b'{"from":"old.gif","to":"new.gif"}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_the_origins_are_asked_for_with_a_plain_get(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json={"icons": [_ORIGIN]}))
    clock = connect(handler)

    result = await _origins(clock)

    assert result == [IconOrigin(**_ORIGIN)]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/icons/origins"
    assert request.read() == b""
    assert "Content-Type" not in request.headers


async def test_setting_an_origin_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    assert await _set(clock) is None

    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/icons/origins"
    assert json.loads(request.read()) == _ORIGIN
    assert list(json.loads(request.read())) == ["name", "hub", "slug", "sha256"]
    assert request.headers["Content-Type"] == "application/json"


async def test_deleting_an_origin_sends_a_delete_with_the_name_in_the_query(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    assert await _delete(clock, "a b&c=d#e%f.gif") is None

    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.path == "/api/v1/icons/origins"
    assert request.url.params["name"] == "a b&c=d#e%f.gif"
    assert list(request.url.params.keys()) == ["name"]
    assert request.read() == b""
    assert "Content-Type" not in request.headers


async def test_no_capabilities_are_read_for_any_of_the_calls(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json={"ok": True, "icons": []}))
    clock = connect(handler)

    await _rename(clock)
    await _origins(clock)
    await _set(clock)
    await _delete(clock)

    assert [r.method for r in handler.requests] == ["POST", "GET", "PUT", "DELETE"]
    assert {r.url.path for r in handler.requests} == {
        "/api/v1/icons/rename",
        "/api/v1/icons/origins",
    }


# What is returned.


async def test_origins_are_returned_in_the_order_of_the_clock(
    connect: Connect,
) -> None:
    entries = [{**_ORIGIN, "name": name} for name in ("c.gif", "a.gif", "b.jpg")]
    clock = connect(_Clock(httpx.Response(200, json={"icons": entries})))

    result = await _origins(clock)

    assert isinstance(result, list)
    assert [origin.name for origin in result] == ["c.gif", "a.gif", "b.jpg"]
    assert all(isinstance(origin, IconOrigin) for origin in result)


async def test_no_origins_are_an_empty_list(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"icons": []})))

    assert await _origins(clock) == []


async def test_unknown_keys_of_an_origin_are_kept(connect: Connect) -> None:
    clock = connect(
        _Clock(httpx.Response(200, json={"icons": [{**_ORIGIN, "added": 1}]}))
    )

    result = await _origins(clock)

    assert isinstance(result, list)
    assert result[0].model_extra == {"added": 1}


@pytest.mark.parametrize(
    "content",
    [b"{}", b"[]", b'{"icons":null}', b'{"icons":{}}', b'{"icons":[1]}', b"", b"x"],
)
async def test_an_answer_without_a_list_of_icons_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _origins(clock)


@pytest.mark.parametrize("name", ["rename", "set_origin", "delete_origin"])
@pytest.mark.parametrize("content", [b'{"ok":false}', b"{}", b"[]", b""])
async def test_a_change_that_is_not_ok_is_an_invalid_answer(
    connect: Connect, name: str, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _CALLS[name](clock)


# What the clock answers.


@pytest.mark.parametrize("name", list(_CALLS))
async def test_a_missing_icon_is_not_found(connect: Connect, name: str) -> None:
    handler = _Clock(_refused(404, "notFound", "icon file not found"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _CALLS[name](clock)

    assert caught.value.code == "notFound"
    assert len(handler.requests) == 1


async def test_a_name_that_is_taken_is_a_conflict_and_is_not_sent_again(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(409, "nameTaken", "name taken", "to"))
    clock = connect(handler)

    with pytest.raises(ConflictError) as caught:
        await _rename(clock)

    assert caught.value.code == "nameTaken"
    assert caught.value.field == "to"
    assert len(handler.requests) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("name", "code", "field"),
    [
        ("rename", "invalidName", "from"),
        ("rename", "invalidName", "to"),
        ("rename", "invalidJson", None),
        ("set_origin", "invalidOrigin", None),
        ("delete_origin", "invalidName", None),
    ],
)
async def test_a_refused_value_is_a_bad_request(
    connect: Connect, name: str, code: str, field: str | None
) -> None:
    clock = connect(_Clock(_refused(400, code, "invalid", field)))

    with pytest.raises(BadRequestError) as caught:
        await _CALLS[name](clock)

    assert caught.value.code == code
    assert caught.value.field == field


async def test_a_body_that_is_too_large_for_the_clock_is_payload_too_large(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_refused(413, "payloadTooLarge", "over 1024 bytes")))

    with pytest.raises(PayloadTooLargeError) as caught:
        await _set(clock)

    assert caught.value.status == 413


async def test_a_store_that_is_full_is_insufficient_storage(connect: Connect) -> None:
    clock = connect(_Clock(_refused(507, "insufficientStorage", "no room for links")))

    with pytest.raises(InsufficientStorageError) as caught:
        await _set(clock)

    assert not isinstance(caught.value, NotPersistedError)


async def test_a_change_that_is_not_saved_yet_is_not_persisted(
    connect: Connect,
) -> None:
    clock = connect(
        _Clock(_refused(507, "insufficientStorage", "the change is not saved yet"))
    )

    with pytest.raises(NotPersistedError):
        await _set(clock)


@pytest.mark.parametrize("name", list(_ALL_CALLS))
async def test_a_storage_error_is_an_api_error_with_its_code(
    connect: Connect, name: str
) -> None:
    handler = _Clock(_refused(500, "storageError", "save failed"))
    clock = connect(handler)
    call = _ALL_CALLS[name]

    with pytest.raises(ApiError) as caught:
        await call(clock)

    assert type(caught.value) is ApiError
    assert caught.value.status == 500
    assert caught.value.code == "storageError"
    assert len(handler.requests) == 1


async def test_an_internal_error_of_a_rename_is_an_api_error(connect: Connect) -> None:
    clock = connect(_Clock(_refused(500, "internalError", "rename failed")))

    with pytest.raises(ApiError) as caught:
        await _rename(clock)

    assert type(caught.value) is ApiError
    assert caught.value.code == "internalError"


# The 403 of the setup mode is documented upstream and was not seen on
# awtrix-linux: the text of this answer is assumed.


@pytest.mark.parametrize("name", list(_ALL_CALLS))
async def test_a_setup_mode_is_forbidden(connect: Connect, name: str) -> None:
    clock = connect(_Clock(_refused(403, "forbidden", "not allowed in setup mode")))
    call = _ALL_CALLS[name]

    with pytest.raises(ForbiddenError):
        await call(clock)


@pytest.mark.parametrize("name", list(_ALL_CALLS))
async def test_a_login_that_fails_is_an_authentication_error(
    connect: Connect, name: str
) -> None:
    handler = _Clock(_refused(401, "unauthorized", "authentication required"))
    clock = connect(handler)
    call = _ALL_CALLS[name]

    with pytest.raises(AuthenticationError):
        await call(clock)

    assert len(handler.requests) == 1


@pytest.mark.parametrize("name", list(_ALL_CALLS))
async def test_a_busy_clock_gets_the_same_request_again(
    connect: Connect, name: str
) -> None:
    ok = httpx.Response(200, json={"ok": True, "icons": []})
    retried = _Clock(error_answer(503, "serviceBusy"), ok)
    clock = connect(retried)
    call = _ALL_CALLS[name]

    await call(clock)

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
        await call(other)
    assert len(busy.requests) == 3


@pytest.mark.parametrize("name", list(_ALL_CALLS))
async def test_a_request_that_times_out_is_not_sent_again(
    connect: Connect, name: str
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)
    call = _ALL_CALLS[name]

    with pytest.raises(RequestTimeout):
        await call(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


# What is refused before anything is sent.


async def test_a_body_of_1024_bytes_is_sent_and_one_of_1025_is_not(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    base = len(json.dumps({**_ORIGIN, "hub": ""}, separators=(",", ":")))

    await _set(clock, hub="h" * (1024 - base))
    with pytest.raises(PayloadTooLargeError) as caught:
        await _set(clock, hub="h" * (1025 - base))

    assert [len(r.content) for r in handler.requests] == [1024]
    assert caught.value.status == 413
    assert "not sent" in str(caught.value)
    assert "h" * 20 not in str(caught.value)


@pytest.mark.parametrize("bad", [None, 1, b"a.gif", ["a"], "a\ud800"])
async def test_a_value_that_is_no_text_sends_nothing(
    connect: Connect, bad: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    for call in (
        _rename(clock, bad, "b.gif"),
        _rename(clock, "a.gif", bad),
        _set(clock, name=bad),
        _set(clock, hub=bad),
        _set(clock, slug=bad),
        _set(clock, sha256=bad),
        _delete(clock, bad),
    ):
        with pytest.raises(ValueError, match=r"."):
            await call

    assert handler.requests == []


async def test_a_refusal_never_shows_the_value(connect: Connect) -> None:
    clock = connect(_Clock())
    bad = _SECRET + "\ud800"

    for call in (
        _rename(clock, bad),
        _set(clock, sha256=bad),
        _delete(clock, bad),
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await call
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_a_form_that_the_clock_refuses_is_left_to_the_clock(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(400, "invalidOrigin", "invalid origin"))
    clock = connect(handler)

    with pytest.raises(BadRequestError):
        await _set(clock, name="x.png", hub="http://h", slug="A B", sha256="XYZ")

    assert len(handler.requests) == 1


async def test_the_debug_log_of_the_library_holds_the_method_and_the_path_only(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock())

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    await _delete(clock, _SECRET + ".gif")

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "DELETE /api/v1/icons/origins answered 200"
    ]
    assert _SECRET not in caplog.text
