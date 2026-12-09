"""Tests for reading the settings of a built-in app."""

import base64
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    BuiltinAppConfig,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    NotFoundError,
    UnavailableError,
)
from awtrixng._requests.apps import get_builtin_config
from awtrixng.models.base import UNSET
from tests.answers import DATE_CONFIG, NO_SETTINGS_CONFIG, TIME_CONFIG
from tests.clients import Connect, Driver, error_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
_VALID_NAMES = ["a", "Time", "Date", "a_b-c", "0", "grp0", "x" * 32, "Active", "ORDER"]
_INVALID_NAMES = [
    "",
    "a b",
    "a.b",
    ".",
    "..",
    "a/b",
    "a?b",
    "a#b",
    "a%20b",
    "ä",
    "x" * 33,
    "active",
    "next",
    "previous",
    "order",
]
_SECRET = "secret value"


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, json=TIME_CONFIG)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _read(clock: Driver, *args: Any, **kwargs: Any) -> BuiltinAppConfig:
    return await resolve(clock.client.apps.builtin_config(*args, **kwargs))


async def test_the_settings_are_read_with_a_get(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    config = await _read(clock, "Time")

    assert type(config) is BuiltinAppConfig
    assert config.name == "Time"
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/apps/builtin/Time/config"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_the_name_can_be_given_by_keyword(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _read(clock, name="Date")

    assert handler.requests[0].url.raw_path == b"/api/v1/apps/builtin/Date/config"


async def test_the_answer_is_parsed(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=DATE_CONFIG)))

    config = await _read(clock, "Date")

    assert config.name == "Date"
    assert len(config.fields) == 13
    assert config.field("dateOrder").value == "dayMonthYear"
    assert config.field("weekdayBar.weekendDays").value == ["sunday", "saturday"]


async def test_an_app_without_settings_has_an_empty_list(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=NO_SETTINGS_CONFIG)))

    config = await _read(clock, "Status")

    assert config.fields == []
    assert config.warnings == []


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_sent_in_the_path(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _read(clock, name)

    assert (
        handler.requests[0].url.raw_path
        == b"/api/v1/apps/builtin/%b/config" % name.encode()
    )


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_is_not_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await _read(clock, name)

    assert handler.requests == []


async def test_a_refused_name_is_not_repeated(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="name") as caught:
        await _read(clock, _SECRET)

    assert _SECRET not in str(caught.value)


@pytest.mark.parametrize("name", ["active", "next", "previous", "order"])
async def test_a_reserved_name_is_shown_as_the_reason(
    connect: Connect, name: str
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="reserved") as caught:
        await _read(clock, name)

    assert name in str(caught.value)


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _read(clock, name)

    assert handler.requests == []


def test_the_builder_makes_a_plain_operation() -> None:
    operation = get_builtin_config("Time")

    assert (operation.method, operation.path) == (
        "GET",
        "/api/v1/apps/builtin/Time/config",
    )
    assert operation.json_body is UNSET
    assert operation.requires is None


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _read(clock, "Time")

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(
        error_answer(503, "serviceBusy"), httpx.Response(200, json=TIME_CONFIG)
    )
    clock = connect(handler)

    config = await _read(clock, "Time")

    assert config.name == "Time"
    assert len(handler.requests) == 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _read(clock, "Time")

    assert len(handler.requests) == 3


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"null",
        b'{"fields":[]}',
        b'{"name":"Time","fields":1}',
    ],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _read(clock, "Time")


async def test_no_capabilities_are_asked_for(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _read(clock, "Time")

    assert [request.url.path for request in handler.requests] == [
        "/api/v1/apps/builtin/Time/config"
    ]
