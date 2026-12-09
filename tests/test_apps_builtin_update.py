"""Tests for changing the settings of a built-in app."""

import base64
import json
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    Color,
    ConfigWriteResult,
    DeviceBusyError,
    ForbiddenError,
    Hsv,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    ScriptError,
    UnavailableError,
)
from awtrixng._requests.apps import update_builtin_config
from tests.clients import Connect, Driver, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_RESULT = {"ok": True, "name": "Time", "error": None}
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
_VALID_NAMES = ["a", "Time", "Date", "a_b-c", "0", "grp0", "x" * 32, "Active", "ORDER"]
_INVALID_NAMES = [
    "",
    "a b",
    "a.b",
    ".",
    "a/b",
    "a%20b",
    "ä",
    "x" * 33,
    "active",
    "next",
    "previous",
    "order",
]
_NO_MAPPINGS: list[object] = [None, "a", b"a", ["a"], [("a", 1)], ("a", 1), 1, True]
_SECRET = "secret value"


def _answer(body: Any = _RESULT) -> httpx.Response:
    return httpx.Response(200, json=body)


def _failure(status: int, code: str, message: str = "reason", **extra: Any) -> Any:
    return httpx.Response(
        status, json={"error": {"code": code, "message": message, **extra}}
    )


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _update(clock: Driver, *args: Any, **kwargs: Any) -> ConfigWriteResult:
    return await resolve(clock.client.apps.update_builtin_config(*args, **kwargs))


async def _change(clock: Driver) -> ConfigWriteResult:
    return await _update(clock, "Time", {"time24h": False})


async def test_a_change_is_sent_with_a_patch_and_a_json_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await _update(clock, "Time", {"time24h": False})

    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/apps/builtin/Time/config"
    assert request.url.query == b""
    assert request.read() == b'{"time24h":false}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_the_arguments_can_be_given_by_keyword(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, name="Date", changes={"dateShowWeekday": True})

    assert handler.requests[0].url.raw_path == b"/api/v1/apps/builtin/Date/config"
    assert handler.requests[0].read() == b'{"dateShowWeekday":true}'


async def test_a_mixed_change_is_sent_as_nested_json(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(
        clock,
        "Time",
        {
            "time24h": False,
            "timeMode": 3,
            "timeSeparatorMode": "blink",
            "timeColor": Color(255, 0, 16),
            "calendarHeaderColor": Hsv(120, 100, 50),
            "calendarTextColor": "#00FF00",
            "calendarBodyColor": 255,
            "weekdayBar.show": True,
            "weekdayBar": {"weekendDays": ("saturday",), "activeColor": None},
        },
    )

    assert json.loads(handler.requests[0].read()) == {
        "time24h": False,
        "timeMode": 3,
        "timeSeparatorMode": "blink",
        "timeColor": "#FF0010",
        "calendarHeaderColor": ["HSV", 120, 100, 50],
        "calendarTextColor": "#00FF00",
        "calendarBodyColor": 255,
        "weekdayBar": {"show": True, "weekendDays": ["saturday"], "activeColor": None},
    }


async def test_a_dotted_key_is_sent_as_an_object(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, "Time", {"weekdayBar.show": False})

    assert handler.requests[0].read() == b'{"weekdayBar":{"show":false}}'


async def test_a_null_color_is_sent_as_null(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, "Time", {"timeColor": None})

    assert handler.requests[0].read() == b'{"timeColor":null}'


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_sent_in_the_path(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, name, {"a": 1})

    assert (
        handler.requests[0].url.raw_path
        == b"/api/v1/apps/builtin/%b/config" % name.encode()
    )


async def test_the_answer_is_parsed(connect: Connect) -> None:
    clock = connect(_Clock(_answer({**_RESULT, "name": "Date", "more": 1})))

    result = await _update(clock, "Date", {"a": 1})

    assert type(result) is ConfigWriteResult
    assert (result.ok, result.name, result.error) == (True, "Date", None)
    assert result.model_extra == {"more": 1}


async def test_raise_for_error_does_nothing_for_a_built_in_app(
    connect: Connect,
) -> None:
    clock = connect(_Clock())

    result = await _change(clock)

    result.raise_for_error()


async def test_an_error_object_is_parsed(connect: Connect) -> None:
    error = {"message": "nil value", "line": 7, "hook": "draw"}
    clock = connect(_Clock(_answer({"ok": True, "name": "clock", "error": error})))

    result = await _update(clock, "clock", {"a": 1})

    assert result.error is not None
    assert (result.error.message, result.error.line, result.error.hook) == (
        "nil value",
        7,
        "draw",
    )
    with pytest.raises(ScriptError, match="nil value"):
        result.raise_for_error()


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_sends_nothing(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await _update(clock, name, {"a": 1})

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_sends_nothing(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _update(clock, name, {"a": 1})

    assert handler.requests == []


@pytest.mark.parametrize("changes", _NO_MAPPINGS)
async def test_changes_that_are_no_mapping_send_nothing(
    connect: Connect, changes: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="changes must be a mapping"):
        await _update(clock, "Time", changes)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({}, "changes must hold at least one setting"),
        ({"weekdayBar": {}}, "weekdayBar: a nested mapping"),
        ({"": 1}, "a key must be a non-empty str"),
        ({"a..b": 1}, "empty part"),
        ({"a.b": 1, "a": {"b": 2}}, "given twice"),
        ({"a": 1.5}, "a float is not accepted"),
        ({"a": 16777216}, "a number must be from 0"),
        ({"a": [255, 0, 0]}, "a color needs Color or Hsv"),
        ({"a": object()}, "cannot be sent"),
    ],
)
async def test_refused_changes_send_nothing(
    connect: Connect, changes: dict[str, object], message: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=message):
        await _update(clock, "Time", changes)

    assert handler.requests == []


async def test_the_name_is_checked_before_the_changes(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="name") as caught:
        await _update(clock, "active", {})
    with pytest.raises(ValueError, match="must be a str"):
        await _update(clock, 1, None)

    assert "changes" not in str(caught.value)


async def test_a_refusal_does_not_show_a_value(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="timeColor") as caught:
        await _update(clock, "Time", {"timeColor": [_SECRET, 1]})

    assert _SECRET not in str(caught.value)


def test_the_body_is_made_when_the_builder_is_called() -> None:
    days = ["saturday"]
    changes: dict[str, Any] = {"weekdayBar": {"weekendDays": days}}

    operation = update_builtin_config("Time", changes)
    days.append("sunday")
    changes["weekdayBar"]["show"] = False

    assert operation.json_body == {"weekdayBar": {"weekendDays": ["saturday"]}}


async def test_the_body_is_made_when_the_call_is_made(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    changes: dict[str, object] = {"time24h": True}

    await _update(clock, "Time", changes)
    changes["time24h"] = False
    await _update(clock, "Time", changes)

    assert [request.read() for request in handler.requests] == [
        b'{"time24h":true}',
        b'{"time24h":false}',
    ]


async def test_the_changes_are_not_changed(connect: Connect) -> None:
    clock = connect(_Clock())
    changes: dict[str, Any] = {"weekdayBar.show": True, "timeColor": Color(1, 2, 3)}

    await _update(clock, "Time", changes)

    assert changes == {"weekdayBar.show": True, "timeColor": Color(1, 2, 3)}


def test_the_builder_makes_a_plain_operation() -> None:
    operation = update_builtin_config("Time", {"time24h": False})

    assert (operation.method, operation.path) == (
        "PATCH",
        "/api/v1/apps/builtin/Time/config",
    )
    assert operation.json_body == {"time24h": False}
    assert operation.requires is None


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_failure(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _change(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


@pytest.mark.parametrize(
    ("message", "field"),
    [
        ("unknown setting", "weekdayBar.nope"),
        ("must be a boolean", "time24h"),
        ("must be a color", "weekdayBar.activeColor"),
        ("out of range", "timeMode"),
    ],
)
async def test_a_wrong_setting_names_its_field(
    connect: Connect, message: str, field: str
) -> None:
    clock = connect(_Clock(_failure(422, "validationFailed", message, field=field)))

    with pytest.raises(InvalidValueError) as caught:
        await _change(clock)

    assert caught.value.field == field
    assert message in str(caught.value)


@pytest.mark.parametrize("message", ["no settings", "body required"])
async def test_an_answer_without_a_field_is_told_apart(
    connect: Connect, message: str
) -> None:
    clock = connect(_Clock(_failure(422, "validationFailed", message)))

    with pytest.raises(InvalidValueError) as caught:
        await _change(clock)

    assert caught.value.field is None
    assert message in str(caught.value)


async def test_a_507_that_says_not_saved_is_told_apart(connect: Connect) -> None:
    clock = connect(
        _Clock(_failure(507, "insufficientStorage", "applied, not saved yet"))
    )

    with pytest.raises(InsufficientStorageError):
        await _change(clock)


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(_failure(503, "serviceBusy"), _answer())
    clock = connect(handler)

    result = await _change(clock)

    assert result.ok is True
    assert [request.read() for request in handler.requests] == [
        b'{"time24h":false}',
        b'{"time24h":false}',
    ]
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(_failure(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _change(clock)

    assert len(handler.requests) == 3


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"null",
        b'{"ok":true}',
        b'{"name":"Time"}',
        b'{"ok":[],"name":"Time"}',
        b'{"ok":true,"name":"Time","error":"x"}',
    ],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _change(clock)


async def test_no_capabilities_are_asked_for(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _change(clock)

    assert [request.url.path for request in handler.requests] == [
        "/api/v1/apps/builtin/Time/config"
    ]
