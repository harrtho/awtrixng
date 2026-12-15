"""Tests for ``scripts.data``, ``scripts.update_data`` and ``scripts.shared`` of both
clients.
"""

import json
import logging
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
    ScriptError,
    ScriptResult,
    SharedValue,
    UnavailableError,
)
from tests.answers import (
    ESP32_CAPABILITIES,
    LINUX_CAPABILITIES,
    TC002_CAPABILITIES,
)
from tests.clients import Connect, error_answer, resolve

_PATH = "/api/v1/apps/clock/data"
_SHARED_PATH = "/api/v1/scripts/shared"
_SECRET = "SECRET-VALUE-7731"
_DATA = {"unl": 7, "best": [12, 40, 9, 0], "on": True, "none": None, "f": 1.5}
_RESULT = {"ok": True, "name": "clock", "error": None}
_FAILED = {
    "ok": True,
    "name": "clock",
    "error": {"message": "attribute_error: 'nil' value", "line": 12, "hook": "setup"},
}
_SHARED = [
    {"owner": "weather", "key": "temp", "type": "real", "value": 21.5, "ageMs": 3200},
    {"owner": "weather", "key": "unit", "type": "string", "value": "C", "ageMs": 3200},
    {"owner": "weather", "key": "up", "type": "bool", "value": True, "ageMs": 5},
    {"owner": "weather", "key": "n", "type": "int", "value": 3, "ageMs": 5},
    {"owner": "weather", "key": "inf", "type": "real", "value": None, "ageMs": 5},
]


class _Clock:
    """A handler that answers in turn, and the last answer stays. Requests are kept."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


def _json(body: Any) -> httpx.Response:
    return httpx.Response(200, json=body)


def _refused(
    status: int, code: str, message: str = "reason", field: str | None = None
) -> httpx.Response:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return httpx.Response(status, json={"error": error})


async def _data(clock: Any, name: Any = "clock") -> dict[str, Any]:
    result: dict[str, Any] = await resolve(clock.client.scripts.data(name))
    return result


async def _change(clock: Any, name: Any = "clock", changes: Any = None) -> ScriptResult:
    result: ScriptResult = await resolve(
        clock.client.scripts.update_data(
            name, {"unl": 7} if changes is None else changes
        )
    )
    return result


async def _shared(clock: Any) -> list[SharedValue]:
    result: list[SharedValue] = await resolve(clock.client.scripts.shared())
    return result


# Reading the data.


async def test_a_read_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(_json(_DATA))
    clock = connect(handler, username="admin", password="pass-word")

    data = await _data(clock)

    assert handler.paths == [_PATH]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == b""
    assert request.headers["Authorization"].startswith("Basic ")
    assert "Content-Type" not in request.headers
    assert data == _DATA


async def test_a_read_needs_no_capability(connect: Connect) -> None:
    handler = _Clock(_json(_DATA))
    clock = connect(handler)

    await _data(clock)

    assert "/api/v1/capabilities" not in handler.paths


async def test_the_data_is_a_plain_dict_with_the_types_of_json(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_json(_DATA)))

    data = await _data(clock)

    assert type(data) is dict
    assert type(data["unl"]) is int
    assert type(data["on"]) is bool
    assert type(data["f"]) is float
    assert data["none"] is None
    assert data["best"] == [12, 40, 9, 0]


async def test_nothing_stored_is_an_empty_dict(connect: Connect) -> None:
    clock = connect(_Clock(_json({})))

    assert await _data(clock) == {}


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"7", b"x", b'{"a":'])
async def test_an_answer_that_is_no_object_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _data(clock)


@pytest.mark.parametrize(
    "name",
    [
        *("active", "next", "previous", "order"),
        *("", ".", "..", "a/b", "a b", "ä", "a" * 33, "a\ud800"),
        *(None, 1, b"a", ["a"]),
    ],
)
async def test_a_refused_name_sends_nothing(connect: Connect, name: Any) -> None:
    handler = _Clock(_json(_DATA))
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _data(clock, name)
    with pytest.raises(ValueError, match=r"."):
        await _change(clock, name)

    assert handler.requests == []


async def test_a_refused_name_is_never_shown(connect: Connect) -> None:
    clock = connect(_Clock(_json(_DATA)))

    for name in (_SECRET + "/x", _SECRET + "\ud800"):
        with pytest.raises(ValueError, match=r".") as read:
            await _data(clock, name)
        with pytest.raises(ValueError, match=r".") as write:
            await _change(clock, name)
        for caught in (read, write):
            assert _SECRET not in str(caught.value)
            assert _SECRET not in repr(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_an_error_answer_of_the_read_raises_its_exception(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _data(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_for_the_read(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _json(_DATA))
    clock = connect(handler)

    assert await _data(clock) == _DATA

    assert handler.paths == [_PATH, _PATH]
    assert len(clock.sleeps) == 1


# What is sent by a change.


async def test_a_change_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler, username="admin", password="pass-word")

    result = await _change(
        clock,
        "clock",
        {"unl": 7, "best": [12, 40, 9, 0], "gone": None, "who": "Ada ä", "r": 1.5},
    )

    assert handler.paths == [_PATH]
    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == (
        '{"unl":7,"best":[12,40,9,0],"gone":null,"who":"Ada ä","r":1.5}'.encode()
    )
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")
    assert isinstance(result, ScriptResult)


async def test_a_character_outside_the_first_plane_is_sent_as_utf8(
    connect: Connect,
) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock, "clock", {"face": "\U0001f600", "\U0001f600": 1})

    (request,) = handler.requests
    assert request.read() == '{"face":"\U0001f600","\U0001f600":1}'.encode()


async def test_a_change_needs_no_capability(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock)

    assert "/api/v1/capabilities" not in handler.paths


async def test_a_nested_value_is_sent_as_it_is(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock, "clock", {"v": {"a": [1, {"z": None}], "b": {}}})

    (request,) = handler.requests
    assert json.loads(request.read()) == {"v": {"a": [1, {"z": None}], "b": {}}}


async def test_the_result_has_no_error_when_the_script_started(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_json(_RESULT)))

    result = await _change(clock)

    assert (result.ok, result.name, result.error) == (True, "clock", None)
    result.raise_for_error()


async def test_a_restarted_script_that_failed_is_a_result_with_its_error(
    connect: Connect,
) -> None:
    handler = _Clock(_json(_FAILED))
    clock = connect(handler)

    result = await _change(clock)

    assert result.error is not None
    assert (result.error.line, result.error.hook) == (12, "setup")
    with pytest.raises(ScriptError) as caught:
        result.raise_for_error()
    assert (caught.value.message, caught.value.line, caught.value.hook) == (
        "attribute_error: 'nil' value",
        12,
        "setup",
    )
    assert len(handler.requests) == 1


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{}", b'{"ok":true}'])
async def test_an_answer_that_is_no_result_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _change(clock)


# What is refused before anything is sent.


async def test_an_empty_mapping_sends_nothing(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    with pytest.raises(ValueError, match="at least one key") as caught:
        await _change(clock, "clock", {})

    assert "restarts" in str(caught.value)
    assert handler.requests == []


@pytest.mark.parametrize(
    "changes",
    [
        None,
        [("who", "x")],
        "who",
        {"who": b"a"},
        {"who": object()},
        {"who": {1}},
        {"who": float("nan")},
        {"who": float("inf")},
        {"who": 10**5000},
        {"who": 2**63},
        {"who": -(2**63) - 1},
        {"who": 1e300},
        {"who": [3.5e38]},
        {"who": "a\x00b"},
        {"who": {"a\x00": 1}},
        {"a\x00": 1},
        {"who": "a\ud800"},
        {"who": [float("nan")]},
        {"who": {"a": b"x"}},
        {"who": {1: 1}},
        {"who": [[[[[[[[[[[[[[[1]]]]]]]]]]]]]]]},
        {"": 1},
        {1: 1},
        {"a\ud800": 1},
        {"ok": 1, "bad": b"x"},
    ],
)
async def test_changes_that_are_refused_send_nothing(
    connect: Connect, changes: Any
) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await resolve(clock.client.scripts.update_data("clock", changes))

    assert handler.requests == []


async def test_a_refusal_never_shows_a_value(connect: Connect) -> None:
    clock = connect(_Clock(_json(_RESULT)))

    for changes in (
        {"who": [_SECRET, b"x"]},
        {"who": _SECRET + "\ud800"},
        {"who": {_SECRET: object()}},
        {"who": {_SECRET + "\ud800": 1}},
        {"who": b"SECRET-VALUE-7731"},
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await _change(clock, "clock", changes)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_a_later_change_of_the_mapping_is_not_sent(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)
    inner = [1, 2]
    changes: dict[str, object] = {"who": "Ada", "list": inner}

    await _change(clock, "clock", changes)
    changes["who"] = "Bob"
    inner.append(3)

    (request,) = handler.requests
    assert request.read() == b'{"who":"Ada","list":[1,2]}'


# The answers of the clock.


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_an_error_answer_raises_its_exception_and_is_not_sent_again(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _change(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_key_that_is_a_setting_names_the_field(connect: Connect) -> None:
    clock = connect(
        _Clock(
            _refused(422, "validationFailed", "'who' is a setting; use /config", "who")
        )
    )

    with pytest.raises(InvalidValueError) as caught:
        await _change(clock, "clock", {"unl": 1, "who": "Ada"})

    assert caught.value.field == "who"
    assert caught.value.message == "'who' is a setting; use /config"


async def test_a_script_that_is_not_there_is_not_found(connect: Connect) -> None:
    clock = connect(_Clock(_refused(404, "notFound", "no such script", "name")))

    with pytest.raises(NotFoundError) as caught:
        await _change(clock, "Time", {"who": "x"})

    assert caught.value.field == "name"


async def test_scripting_that_is_off_is_unavailable(connect: Connect) -> None:
    clock = connect(_Clock(_refused(503, "unavailable", "scripting is off")))

    with pytest.raises(UnavailableError) as caught:
        await _change(clock)

    assert caught.value.message == "scripting is off"


async def test_a_busy_clock_gets_the_identical_bytes_again(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), _json(_RESULT))
    clock = connect(retried)

    await _change(clock, "clock", {"who": "Ä", "n": [2.5, None]})

    first, second = retried.requests
    assert first.read() == second.read()
    assert first.read() == '{"who":"Ä","n":[2.5,null]}'.encode()
    assert (first.method, first.url, dict(first.headers)) == (
        second.method,
        second.url,
        dict(second.headers),
    )
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _change(other)
    assert len(busy.requests) == 3


async def test_a_request_that_times_out_is_never_sent_again(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _change(clock)
    with pytest.raises(RequestTimeout):
        await _data(clock)
    with pytest.raises(RequestTimeout):
        await _shared(clock)

    assert [r.method for r in requests] == ["PATCH", "GET", "GET"]
    assert clock.sleeps == []


async def test_a_change_uses_the_normal_timeout_of_the_client(
    connect: Connect,
) -> None:
    seen: list[dict[str, float | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.extensions["timeout"]))
        return _json(_RESULT)

    clock = connect(handler, timeout=7.0, upload_timeout=99.0)

    await _change(clock)

    assert set(seen[0].values()) == {7.0}


async def test_a_repeated_change_is_sent_as_it_is(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock)
    await _change(clock)

    first, second = handler.requests
    assert first.read() == second.read()


# The shared values.


async def test_the_shared_values_are_read_with_a_plain_get(connect: Connect) -> None:
    handler = _Clock(_json(_SHARED))
    clock = connect(handler, username="admin", password="pass-word")

    values = await _shared(clock)

    assert handler.paths == [_SHARED_PATH]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _SHARED_PATH.encode()
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"].startswith("Basic ")
    assert len(values) == 5


async def test_the_shared_values_need_no_capability(connect: Connect) -> None:
    handler = _Clock(_json(_SHARED))
    clock = connect(handler)

    await _shared(clock)

    assert "/api/v1/capabilities" not in handler.paths


async def test_the_shared_values_keep_their_types_and_order(connect: Connect) -> None:
    clock = connect(_Clock(_json(_SHARED)))

    values = await _shared(clock)

    assert [type(value) for value in values] == [SharedValue] * 5
    assert [value.key for value in values] == ["temp", "unit", "up", "n", "inf"]
    assert [value.type for value in values] == ["real", "string", "bool", "int", "real"]
    assert values[0].value == 21.5
    assert values[2].value is True
    assert type(values[3].value) is int
    assert values[4].value is None
    assert values[0].age_ms == 3200


async def test_nothing_shared_is_an_empty_list(connect: Connect) -> None:
    clock = connect(_Clock(_json([])))

    assert await _shared(clock) == []


@pytest.mark.parametrize("content", [b"", b"{}", b"null", b"7", b"x", b"[1]"])
async def test_an_answer_that_is_no_list_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _shared(clock)


@pytest.mark.parametrize(
    ("status", "code", "message", "expected"),
    [
        (401, "unauthorized", "authentication required", AuthenticationError),
        (503, "unavailable", "no scripting", UnavailableError),
        (500, "internalError", "reason", ApiError),
    ],
)
async def test_an_error_answer_of_the_shared_values_raises_its_exception(
    connect: Connect, status: int, code: str, message: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code, message))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _shared(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert caught.value.message == message
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_for_the_shared_values(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _json(_SHARED))
    clock = connect(handler)

    assert len(await _shared(clock)) == 5

    assert handler.paths == [_SHARED_PATH, _SHARED_PATH]
    assert len(clock.sleeps) == 1


# What is logged.


async def test_the_debug_log_holds_neither_the_values_nor_the_answer(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(_refused(422, "validationFailed", _SECRET, "who")))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    with pytest.raises(InvalidValueError):
        await _change(clock, "clock", {"who": _SECRET})

    own = [r.getMessage() for r in caplog.records if r.name == "awtrixng"]
    assert "PATCH /api/v1/apps/clock/data answered 422" in own
    assert _SECRET not in caplog.text


async def test_the_debug_log_holds_neither_the_data_nor_the_shared_values(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    secret_data = {"token": _SECRET}
    secret_shared = [
        {"owner": "w", "key": "k", "type": "string", "value": _SECRET, "ageMs": 1}
    ]
    clock = connect(_Clock(_json(secret_data)))
    other = connect(_Clock(_json(secret_shared)))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    assert await _data(clock) == secret_data
    assert (await _shared(other))[0].value == _SECRET

    own = [r.getMessage() for r in caplog.records if r.name == "awtrixng"]
    assert "GET /api/v1/apps/clock/data answered 200" in own
    assert "GET /api/v1/scripts/shared answered 200" in own
    assert _SECRET not in caplog.text


# The size of a body is checked against the limit of the platform before it is sent.


class _Sized:
    """A handler that answers the capabilities and a result for everything else."""

    def __init__(self, capabilities: dict[str, Any]) -> None:
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json=self.capabilities)
        return httpx.Response(200, json=_RESULT)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


_SIZED_CALLS = ["update_data", "update_config"]


async def _send_sized(clock: Any, call: str, size: int) -> ScriptResult:
    changes = {"k": "x" * size}
    result: ScriptResult = await resolve(
        getattr(clock.client.scripts, call)("clock", changes)
    )
    return result


@pytest.mark.parametrize("call", _SIZED_CALLS)
async def test_a_body_above_two_mebibytes_is_refused_on_a_tc002_after_the_capabilities(
    connect: Connect, call: str
) -> None:
    handler = _Sized(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as raised:
        await _send_sized(clock, call, 3 * 1024 * 1024)

    assert handler.paths == ["/api/v1/capabilities"]
    assert "xxxx" not in str(raised.value)


@pytest.mark.parametrize("call", _SIZED_CALLS)
async def test_a_body_of_9000_bytes_is_refused_on_an_esp32_after_the_capabilities(
    connect: Connect, call: str
) -> None:
    handler = _Sized(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _send_sized(clock, call, 9000)

    assert handler.paths == ["/api/v1/capabilities"]


@pytest.mark.parametrize("call", _SIZED_CALLS)
async def test_a_body_of_9000_bytes_is_sent_to_a_clock_with_a_big_limit(
    connect: Connect, call: str
) -> None:
    handler = _Sized(LINUX_CAPABILITIES)
    clock = connect(handler)

    result = await _send_sized(clock, call, 9000)

    assert result.ok is True
    assert handler.paths[-1] == _PATH or handler.paths[-1].endswith("/config")
    assert len(handler.requests[-1].content) > 9000
