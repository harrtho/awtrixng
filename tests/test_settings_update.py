"""Tests for changing the settings of the clock."""

import base64
import json
from datetime import timedelta
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    Color,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotPersistedError,
    Scroll,
    Settings,
    SettingsUpdate,
    UnavailableError,
    WeekdayBarUpdate,
)
from awtrixng._requests.settings import update_settings
from tests.answers import SETTINGS_E, SETTINGS_LINUX, SETTINGS_T
from tests.clients import Connect, Driver, resolve
from tests.hardware.transport import (
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
)
from tests.unknown_fields import unknown_fields

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_ANSWERS = [SETTINGS_E, SETTINGS_T, SETTINGS_LINUX]
_IDS = ["esp32", "tc002", "linux"]


def _failure(status: int, code: str, message: str = "reason", **extra: Any) -> Any:
    return httpx.Response(
        status, json={"error": {"code": code, "message": message, **extra}}
    )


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


async def _update(clock: Driver, update: Any) -> Settings:
    return await resolve(clock.client.settings.update(update))


async def _change(clock: Driver) -> Settings:
    return await _update(clock, SettingsUpdate(brightness=5))


async def test_the_settings_are_changed_with_a_patch(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    settings = await _update(clock, SettingsUpdate(brightness=5))

    assert type(settings) is Settings
    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/settings"
    assert request.url.query == b""
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"
    assert request.read() == b'{"brightness":5}'


async def test_the_body_is_compact_and_in_the_order_of_the_model(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    update = SettingsUpdate(
        date_weekday_bar=WeekdayBarUpdate(show=True),
        weekday_bar=WeekdayBarUpdate(
            weekend_days=["monday", "friday"], active_color=Color(1, 2, 3)
        ),
        time_24h=False,
        app_duration_ms=timedelta(seconds=2),
        scroll=Scroll(speed=50, mode="loop"),
        text_color="#00ff00",
        time_color=None,
        gamma=2,
        brightness=5,
    )

    await _update(clock, update)

    assert handler.requests[0].read() == (
        b'{"brightness":5,"gamma":2.0,"textColor":"#00FF00",'
        b'"scroll":{"mode":"loop","speed":50},"appDurationMs":2000,'
        b'"timeColor":null,"time24h":false,'
        b'"weekdayBar":{"weekendDays":["monday","friday"],"activeColor":"#010203"},'
        b'"dateWeekdayBar":{"show":true}}'
    )


async def test_a_scroll_word_is_sent_as_a_word(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, SettingsUpdate(scroll="loop"))

    assert handler.requests[0].read() == b'{"scroll":"loop"}'


@pytest.mark.parametrize("answer", _ANSWERS, ids=_IDS)
async def test_the_answer_is_parsed_as_settings(
    connect: Connect, answer: dict[str, Any]
) -> None:
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    settings = await _change(clock)

    assert settings.model_dump(mode="json", by_alias=True, exclude_unset=True) == answer
    assert unknown_fields(settings) == []


async def test_a_null_color_and_a_missing_key_are_told_apart(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=SETTINGS_LINUX)))

    settings = await _change(clock)

    assert settings.time_color is None
    assert "time_color" in settings.model_fields_set


async def test_unknown_keys_of_the_answer_are_kept(connect: Connect) -> None:
    answer = {**SETTINGS_LINUX, "newKey": [1]}
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    settings = await _change(clock)

    assert settings.model_extra == {"newKey": [1]}


async def test_only_one_request_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _change(clock)

    assert [(r.method, r.url.path) for r in handler.requests] == [
        ("PATCH", "/api/v1/settings")
    ]


async def test_each_call_returns_an_object_of_its_own(connect: Connect) -> None:
    clock = connect(_Clock())

    first = await _change(clock)
    second = await _change(clock)

    assert first == second
    assert first is not second
    assert first.scroll is not second.scroll


async def test_the_round_trip_idiom(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    settings = await resolve(clock.client.settings.get())
    update = settings.to_update()
    update.auto_transition = False
    await _update(clock, update)

    get, patch = handler.requests
    assert (get.method, patch.method) == ("GET", "PATCH")
    body = json.loads(patch.read())
    assert body == {**SETTINGS_LINUX, "autoTransition": False}


def test_the_builder_makes_a_plain_operation() -> None:
    operation = update_settings(SettingsUpdate(brightness=5))

    assert (operation.method, operation.path) == ("PATCH", "/api/v1/settings")
    assert operation.json_body == {"brightness": 5}
    assert operation.requires is None
    assert operation.query == {}


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (500, "internal", ApiError),
        (405, "methodNotAllowed", ApiError),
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
        ("must be a non-negative integer", "scroll.speed"),
        ("must be weekday names", "weekdayBar.weekendDays"),
        ("out of range", "brightness"),
        ("unknown field", "clockFace"),
        ("must be one of: normal reverse", "transitionDirection"),
    ],
)
async def test_a_wrong_setting_names_its_field(
    connect: Connect, message: str, field: str
) -> None:
    handler = _Clock(_failure(422, "validationFailed", message, field=field))
    clock = connect(handler)

    with pytest.raises(InvalidValueError) as caught:
        await _change(clock)

    assert caught.value.field == field
    assert message in str(caught.value)
    assert len(handler.requests) == 1


async def test_a_507_that_says_not_saved_is_told_apart(connect: Connect) -> None:
    clock = connect(
        _Clock(_failure(507, "insufficientStorage", "applied, not saved yet"))
    )

    with pytest.raises(NotPersistedError):
        await _change(clock)


async def test_another_507_is_a_plain_error(connect: Connect) -> None:
    clock = connect(_Clock(_failure(507, "insufficientStorage", "disk full")))

    with pytest.raises(InsufficientStorageError) as caught:
        await _change(clock)

    assert not isinstance(caught.value, NotPersistedError)


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(
        _failure(503, "serviceBusy"), httpx.Response(200, json=SETTINGS_LINUX)
    )
    clock = connect(handler)

    settings = await _change(clock)

    assert settings.brightness == SETTINGS_LINUX["brightness"]
    assert [request.read() for request in handler.requests] == [
        b'{"brightness":5}',
        b'{"brightness":5}',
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
        b'"settings"',
        b'{"brightness":"x"}',
        b'{"scroll":[]}',
        b'{"textColor":"red"}',
    ],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _change(clock)


async def test_an_answer_that_is_a_valid_object_without_settings_is_taken(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={})))

    settings = await _change(clock)

    assert settings.model_fields_set == set()


def _in_place_update() -> SettingsUpdate:
    bar = WeekdayBarUpdate(weekend_days=["sunday"])
    assert bar.weekend_days is not None
    bar.weekend_days.append("Monday")  # type: ignore[attr-defined]
    return SettingsUpdate(weekday_bar=bar)


@pytest.mark.parametrize(
    ("update", "message"),
    [
        (None, "must be a SettingsUpdate, not NoneType"),
        ({"brightness": 5}, "must be a SettingsUpdate, not dict"),
        (Settings(brightness=5), "must be a SettingsUpdate, not Settings"),
        (Scroll(mode="loop"), "must be a SettingsUpdate, not Scroll"),
        ("brightness", "must be a SettingsUpdate, not str"),
        (SettingsUpdate(), "sets nothing"),
        (SettingsUpdate(scroll=Scroll()), "scroll sets nothing"),
        (SettingsUpdate(weekday_bar=WeekdayBarUpdate()), "weekday_bar sets nothing"),
        (
            SettingsUpdate(date_weekday_bar=WeekdayBarUpdate()),
            "date_weekday_bar sets nothing",
        ),
        (
            SettingsUpdate(brightness=5, scroll=Scroll()),
            "scroll sets nothing",
        ),
        (_in_place_update(), "invalid value"),
    ],
)
async def test_a_refused_update_sends_nothing(
    connect: Connect, update: Any, message: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=message) as caught:
        await _update(clock, update)

    assert handler.requests == []
    assert "Monday" not in str(caught.value)


async def test_an_update_that_was_emptied_in_place_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    update = SettingsUpdate(brightness=5)
    update.model_fields_set.clear()

    with pytest.raises(ValueError, match="sets nothing"):
        await _update(clock, update)

    assert handler.requests == []


async def test_a_nested_object_that_sets_a_member_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(
        clock,
        SettingsUpdate(
            scroll=Scroll(speed=0), weekday_bar=WeekdayBarUpdate(show=False)
        ),
    )

    assert handler.requests[0].read() == (
        b'{"scroll":{"speed":0},"weekdayBar":{"show":false}}'
    )


async def test_a_later_change_of_the_update_is_not_seen(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    update = SettingsUpdate(brightness=5, scroll=Scroll(speed=10))

    await _update(clock, update)
    update.brightness = 9
    assert isinstance(update.scroll, Scroll)
    update.scroll.speed = 99
    await _update(clock, update)

    assert [request.read() for request in handler.requests] == [
        b'{"brightness":5,"scroll":{"speed":10}}',
        b'{"brightness":9,"scroll":{"speed":99}}',
    ]


async def test_the_update_is_not_changed(connect: Connect) -> None:
    clock = connect(_Clock())
    update = SettingsUpdate(
        brightness=5, time_color=None, app_duration_ms=timedelta(seconds=1)
    )
    before = update.model_copy(deep=True)

    await _update(clock, update)

    assert update == before
    assert update.model_fields_set == before.model_fields_set
    assert update.app_duration_ms == 1000


async def test_wrong_arguments_are_a_type_error(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    group: Any = clock.client.settings

    with pytest.raises(TypeError):
        await resolve(group.update())
    with pytest.raises(TypeError):
        await resolve(group.update(SettingsUpdate(brightness=1), 2))
    with pytest.raises(TypeError):
        await resolve(group.update(update=SettingsUpdate(brightness=1), x=1))

    assert handler.requests == []


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")


@pytest.mark.parametrize("writes", [False, True])
def test_the_hardware_guard_refuses_the_change_for_the_sync_client(
    writes: bool,
) -> None:
    transport = SafeTransport(_NeverCalled(), writes=writes)
    with AwtrixClient("clock.invalid", transport=transport) as client:
        with pytest.raises(RefusedRequestError):
            client.settings.update(SettingsUpdate(brightness=5))
        with pytest.raises(RefusedRequestError):
            client.settings.update(SettingsUpdate(scroll="loop", uppercase=False))


@pytest.mark.parametrize("writes", [False, True])
async def test_the_hardware_guard_refuses_the_change_for_the_async_client(
    writes: bool,
) -> None:
    transport = SafeAsyncTransport(_NeverCalled(), writes=writes)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        with pytest.raises(RefusedRequestError):
            await client.settings.update(SettingsUpdate(brightness=5))
        with pytest.raises(RefusedRequestError):
            await client.settings.update(SettingsUpdate(scroll="loop", uppercase=False))
