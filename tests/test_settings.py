"""Tests for reading the settings of the clock."""

import base64
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AsyncSettingsResource,
    AuthenticationError,
    AwtrixClient,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    Settings,
    SettingsResource,
    UnavailableError,
)
from awtrixng._requests.settings import get_settings
from awtrixng.models.base import UNSET
from tests.answers import SETTINGS_E, SETTINGS_LINUX, SETTINGS_T
from tests.clients import Connect, Driver, error_answer, resolve
from tests.unknown_fields import unknown_fields

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, json=SETTINGS_LINUX)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _read(clock: Driver, *args: Any, **kwargs: Any) -> Settings:
    return await resolve(clock.client.settings.get(*args, **kwargs))


async def test_the_settings_are_read_with_a_get(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    settings = await _read(clock)

    assert type(settings) is Settings
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/settings"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    "answer", [SETTINGS_E, SETTINGS_T, SETTINGS_LINUX], ids=["esp32", "tc002", "linux"]
)
async def test_the_answer_is_parsed(connect: Connect, answer: dict[str, Any]) -> None:
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    settings = await _read(clock)

    assert settings.brightness == answer["brightness"]
    assert settings.auto_transition is answer["autoTransition"]
    assert settings.model_dump(mode="json", by_alias=True, exclude_unset=True) == answer
    assert unknown_fields(settings) == []


async def test_a_key_that_was_not_sent_is_none(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=SETTINGS_E)))

    settings = await _read(clock)

    assert settings.clock_face is None
    assert "clock_face" not in settings.model_fields_set
    assert settings.time_color is not None


async def test_a_null_color_is_sent_and_none(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=SETTINGS_LINUX)))

    settings = await _read(clock)

    assert settings.time_color is None
    assert "time_color" in settings.model_fields_set


async def test_an_unknown_top_level_key_is_kept(connect: Connect) -> None:
    answer = {**SETTINGS_LINUX, "newKey": [1]}
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    settings = await _read(clock)

    assert settings.model_extra == {"newKey": [1]}


async def test_only_one_request_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _read(clock)

    assert [request.url.path for request in handler.requests] == ["/api/v1/settings"]


async def test_each_call_returns_an_object_of_its_own(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    first = await _read(clock)
    second = await _read(clock)

    assert first == second
    assert first is not second
    assert first.scroll is not second.scroll
    assert len(handler.requests) == 2


async def test_no_argument_is_taken(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await _read(clock, 1)

    assert handler.requests == []


def test_the_builder_makes_a_plain_operation() -> None:
    operation = get_settings()

    assert (operation.method, operation.path) == ("GET", "/api/v1/settings")
    assert operation.json_body is UNSET
    assert operation.requires is None
    assert operation.query == {}


async def test_the_clients_have_a_settings_group() -> None:
    sync_client = AwtrixClient("clock.invalid")
    async_client = AsyncAwtrixClient("clock.invalid")

    try:
        assert type(sync_client.settings) is SettingsResource
        assert type(async_client.settings) is AsyncSettingsResource
    finally:
        sync_client.close()
        await async_client.aclose()
    assert "SettingsResource" in awtrixng.__all__
    assert "AsyncSettingsResource" in awtrixng.__all__


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (503, "unavailable", UnavailableError),
        (500, "internal", ApiError),
        (405, "methodNotAllowed", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _read(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(
        error_answer(503, "serviceBusy"), httpx.Response(200, json=SETTINGS_LINUX)
    )
    clock = connect(handler)

    settings = await _read(clock)

    assert settings.brightness == SETTINGS_LINUX["brightness"]
    assert len(handler.requests) == 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _read(clock)

    assert len(handler.requests) == 3


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"null",
        b'"settings"',
        b'{"brightness":"x"}',
        b'{"scroll":[]}',
        b'{"textColor":"red"}',
    ],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _read(clock)
