"""Tests for ``scripts.config`` and ``scripts.update_config`` of both clients."""

import json
import logging
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    Color,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    Hsv,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    RequestTimeout,
    ScriptConfig,
    ScriptError,
    ScriptResult,
    UnavailableError,
)
from tests.clients import Connect, error_answer, resolve

_PATH = "/api/v1/apps/clock/config"
_SECRET = "SECRET-VALUE-7731"
_CONFIG = {
    "name": "clock",
    "fields": [
        {
            "key": "who",
            "type": "text",
            "label": "Name",
            "hint": "Anna",
            "maxlen": 8,
            "default": "World",
            "value": "Ada",
        },
        {
            "key": "tint",
            "type": "color",
            "label": "Color",
            "default": 1,
            "value": 65280,
        },
    ],
    "warnings": ["line 4: bad: unknown type ''"],
}
_RESULT = {"ok": True, "name": "clock", "error": None}
_FAILED = {
    "ok": True,
    "name": "clock",
    "error": {"message": "attribute_error: 'nil' value", "line": 11, "hook": "setup"},
}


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


def _json(body: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json=body)


def _refused(
    status: int, code: str, message: str = "reason", field: str | None = None
) -> httpx.Response:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return httpx.Response(status, json={"error": error})


async def _config(clock: Any, name: Any = "clock") -> ScriptConfig:
    result: ScriptConfig = await resolve(clock.client.scripts.config(name))
    return result


async def _change(clock: Any, name: Any = "clock", changes: Any = None) -> ScriptResult:
    result: ScriptResult = await resolve(
        clock.client.scripts.update_config(
            name, {"who": "Ada"} if changes is None else changes
        )
    )
    return result


# Reading.


async def test_a_read_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(_json(_CONFIG))
    clock = connect(handler, username="admin", password="pass-word")

    config = await _config(clock)

    assert handler.paths == [_PATH]
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == b""
    assert request.headers["Authorization"].startswith("Basic ")
    assert "Content-Type" not in request.headers
    assert isinstance(config, ScriptConfig)


async def test_a_read_needs_no_capability(connect: Connect) -> None:
    handler = _Clock(_json(_CONFIG))
    clock = connect(handler)

    await _config(clock)

    assert "/api/v1/capabilities" not in handler.paths


async def test_the_settings_are_returned_with_their_types(connect: Connect) -> None:
    clock = connect(_Clock(_json(_CONFIG)))

    config = await _config(clock)

    assert config.name == "clock"
    assert config.field("who").value == "Ada"
    assert config.field("who").hint == "Anna"
    assert config.field("tint").value_as_color() == Color(0, 255, 0)
    assert config.warnings == ["line 4: bad: unknown type ''"]


async def test_a_script_without_settings_has_no_fields(connect: Connect) -> None:
    clock = connect(_Clock(_json({"name": "clock", "fields": [], "warnings": []})))

    assert (await _config(clock)).fields == []


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{}", b"x"])
async def test_an_answer_that_is_no_config_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _config(clock)


@pytest.mark.parametrize(
    "name",
    [
        *("active", "next", "previous", "order"),
        *("", ".", "..", "a/b", "a b", "ä", "a" * 33, "a\ud800"),
        *(None, 1, b"a", ["a"]),
    ],
)
async def test_a_refused_name_sends_nothing(connect: Connect, name: Any) -> None:
    handler = _Clock(_json(_CONFIG))
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _config(clock, name)
    with pytest.raises(ValueError, match=r"."):
        await _change(clock, name)

    assert handler.requests == []


async def test_a_refused_name_is_never_shown(connect: Connect) -> None:
    clock = connect(_Clock(_json(_CONFIG)))

    for name in (_SECRET + "/x", _SECRET + "\ud800"):
        with pytest.raises(ValueError, match=r".") as read:
            await _config(clock, name)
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
        (409, "scriptsOnHost", ConflictError),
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
        await _config(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_asked_again_for_the_read(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _json(_CONFIG))
    clock = connect(handler)

    assert (await _config(clock)).name == "clock"

    assert handler.paths == [_PATH, _PATH]
    assert len(clock.sleeps) == 1


# What is sent by a change.


async def test_a_change_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler, username="admin", password="pass-word")

    result = await _change(
        clock, "clock", {"who": "Ada ä", "on": False, "every": 20, "r": 1.5}
    )

    assert handler.paths == [_PATH]
    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == _PATH.encode()
    assert request.read() == '{"who":"Ada ä","on":false,"every":20,"r":1.5}'.encode()
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")
    assert isinstance(result, ScriptResult)


async def test_a_change_needs_no_capability(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock)

    assert "/api/v1/capabilities" not in handler.paths


async def test_colors_are_sent_as_text_and_as_a_list(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    await _change(clock, "clock", {"tint": Color(0, 255, 0), "glow": Hsv(120, 100, 50)})

    (request,) = handler.requests
    assert json.loads(request.read()) == {
        "tint": "#00FF00",
        "glow": ["HSV", 120, 100, 50],
    }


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
    assert (result.error.line, result.error.hook) == (11, "setup")
    with pytest.raises(ScriptError) as caught:
        result.raise_for_error()
    assert (caught.value.message, caught.value.line, caught.value.hook) == (
        "attribute_error: 'nil' value",
        11,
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

    with pytest.raises(ValueError, match="at least one setting"):
        await _change(clock, "clock", {})

    assert handler.requests == []


@pytest.mark.parametrize(
    "changes",
    [
        None,
        [("who", "x")],
        "who",
        {"who": None},
        {"who": ["a"]},
        {"who": {"a": 1}},
        {"who": b"a"},
        {"who": float("nan")},
        {"who": float("inf")},
        {"who": 10**5000},
        {"who": "a\ud800"},
        {"a b": 1},
        {"": 1},
        {1: 1},
        {"a" * 25: 1},
        {"ok": 1, "bad": None},
    ],
)
async def test_changes_that_are_refused_send_nothing(
    connect: Connect, changes: Any
) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await resolve(clock.client.scripts.update_config("clock", changes))

    assert handler.requests == []


async def test_a_refusal_never_shows_a_value_or_a_key(connect: Connect) -> None:
    clock = connect(_Clock(_json(_RESULT)))

    for changes in (
        {"who": [_SECRET]},
        {"who": _SECRET + "\ud800"},
        {_SECRET: 1},
        {_SECRET + "\ud800": 1},
        {"who": {_SECRET: 1}},
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await _change(clock, "clock", changes)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_a_later_change_of_the_mapping_is_not_sent(connect: Connect) -> None:
    handler = _Clock(_json(_RESULT))
    clock = connect(handler)
    changes: dict[str, object] = {"who": "Ada"}

    await _change(clock, "clock", changes)
    changes["who"] = "Bob"

    (request,) = handler.requests
    assert request.read() == b'{"who":"Ada"}'


# The answers of the clock.


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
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


async def test_a_refused_change_names_the_field(connect: Connect) -> None:
    clock = connect(
        _Clock(_refused(422, "validationFailed", "mode: not an option", "mode"))
    )

    with pytest.raises(InvalidValueError) as caught:
        await _change(clock, "clock", {"who": "Ada", "mode": "nope"})

    assert caught.value.field == "mode"
    assert caught.value.message == "mode: not an option"


async def test_a_script_that_is_not_there_is_not_found(connect: Connect) -> None:
    clock = connect(_Clock(_refused(404, "notFound", "no such script", "name")))

    with pytest.raises(NotFoundError) as caught:
        await _change(clock, "Time", {"who": "x"})

    assert caught.value.field == "name"


async def test_a_busy_clock_gets_the_identical_bytes_again(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), _json(_RESULT))
    clock = connect(retried)

    await _change(clock, "clock", {"who": "Ä", "n": 2.5})

    first, second = retried.requests
    assert first.read() == second.read()
    assert first.read() == '{"who":"Ä","n":2.5}'.encode()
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
        await _config(clock)

    assert [r.method for r in requests] == ["PATCH", "GET"]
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


# What is logged.


async def test_the_debug_log_holds_neither_the_values_nor_the_answer(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(_refused(422, "validationFailed", _SECRET, "who")))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    with pytest.raises(InvalidValueError):
        await _change(clock, "clock", {"who": _SECRET})

    own = [r.getMessage() for r in caplog.records if r.name == "awtrixng"]
    assert "PATCH /api/v1/apps/clock/config answered 422" in own
    assert _SECRET not in caplog.text
