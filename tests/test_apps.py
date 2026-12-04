"""Tests for the app methods of both clients."""

import base64
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotPersistedError,
    PayloadTooLargeError,
    PushedApp,
    UnavailableError,
)
from awtrixng._requests.apps import delete_app, push_app
from awtrixng._requests.limits import LARGE_LIMIT, SMALL_LIMIT
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_CAPABILITIES = b"/api/v1/capabilities"
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
# What is no pushed app.
_NO_APPS: list[object] = [
    None,
    "text",
    {"text": "Hi"},
    1,
    [PushedApp(text="Hi")],
    PushedApp,
    awtrixng.Payload(text="Hi"),
    awtrixng.Notification(text="Hi"),
]
# A pushed app of each kind of content, and its body.
_WITH_CONTENT: list[tuple[dict[str, Any], bytes]] = [
    ({"text": "Hi"}, b'{"text":"Hi"}'),
    ({"text": " "}, b'{"text":" "}'),
    ({"icon": "1234"}, b'{"icon":"1234"}'),
    ({"icons": [{"icon": "1"}]}, b'{"icons":[{"icon":"1"}]}'),
    ({"bar_chart": [1]}, b'{"barChart":[1]}'),
    ({"line_chart": [0]}, b'{"lineChart":[0]}'),
    ({"progress": 0}, b'{"progress":0}'),
    ({"background_color": "#000000"}, b'{"backgroundColor":"#000000"}'),
    ({"effect": "Fade"}, b'{"effect":"Fade"}'),
    ({"overlay": "rain"}, b'{"overlay":"rain"}'),
]
# What the clock took and showed as a blank app, and that is refused.
_WITHOUT_CONTENT: list[dict[str, Any]] = [
    {},
    {"text": ""},
    {"text": []},
    {"icon": ""},
    {"icons": []},
    {"bar_chart": []},
    {"line_chart": []},
    {"draw": []},
    {"effect": ""},
    {"overlay": ""},
    {"text": "", "icon": "", "icons": [], "effect": ""},
    # What only says how an app is handled.
    {"duration_ms": 5000},
    {"repeat": 2},
    {"lifetime_ms": 5000},
    {"lifetime_expiry": "mark"},
    {"duration_ms": 1, "repeat": 1, "lifetime_ms": 1, "lifetime_expiry": "remove"},
]
_VALID_NAMES = ["a", "Weather", "a_b-c", "0", "x" * 32, "Active", "ORDER", "Next"]
_INVALID_NAMES = [
    "",
    "a b",
    "a.b",
    ".",
    "..",
    "a/b",
    "a\\b",
    "a\nb",
    "a%20b",
    "a?b",
    "ä",
    "x" * 33,
    "active",
    "next",
    "previous",
    "order",
]


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class _CapableClock(_Clock):
    """A clock that tells its capabilities, and answers all else with success."""

    def __init__(self, capabilities: dict[str, Any]) -> None:
        super().__init__()
        self.capabilities = capabilities

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/capabilities":
            self.requests.append(request)
            return httpx.Response(200, json=self.capabilities)
        return super().__call__(request)


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


async def _push(clock: Driver, app: Any = None, name: Any = "weather") -> None:
    if app is None:
        app = PushedApp(text="Hi")
    await resolve(clock.client.apps.push(name, app))


async def _delete(clock: Driver, name: Any = "weather") -> None:
    await resolve(clock.client.apps.delete(name))


_Call = Callable[[Driver], Awaitable[None]]


async def _push_text(clock: Driver) -> None:
    await _push(clock)


async def _delete_weather(clock: Driver) -> None:
    await _delete(clock)


# Each call, with the method and the path of its request.
_both_calls = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_push_text, "PUT", b"/api/v1/apps/pushed/weather", id="push"),
        pytest.param(_delete_weather, "DELETE", b"/api/v1/apps/weather", id="delete"),
    ],
)


@pytest.mark.parametrize(
    "name", ["AppsResource", "AsyncAppsResource", "PushedApp", "LifetimeExpiry"]
)
def test_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


async def test_an_app_is_pushed_as_json(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)
    app = PushedApp(
        text="Weather",
        text_color="#f00",
        duration_ms=4000,
        lifetime_ms=60_000,
        lifetime_expiry="mark",
    )

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.push("weather", app)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/apps/pushed/weather"
    assert request.read() == (
        b'{"text":"Weather","textColor":"#FF0000","durationMs":4000,'
        b'"lifetimeMs":60000,"lifetimeExpiry":"mark"}'
    )
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_a_lifetime_as_a_timedelta_is_sent_in_milliseconds(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push(clock, PushedApp(text="Hi", lifetime_ms=timedelta(seconds=3)))

    (request,) = handler.requests
    assert request.read() == b'{"text":"Hi","lifetimeMs":3000}'


@pytest.mark.parametrize(("fields", "body"), _WITH_CONTENT)
async def test_content_is_sent(
    connect: Connect, fields: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push(clock, PushedApp(**fields))

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize("fields", _WITHOUT_CONTENT)
async def test_an_app_without_content_is_refused(
    connect: Connect, fields: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="something to show"):
        await _push(clock, PushedApp(**fields))

    assert handler.requests == []


async def test_the_fields_that_count_are_named(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="text, icon, icons"):
        await _push(clock, PushedApp())


@pytest.mark.parametrize("app", _NO_APPS)
async def test_only_a_pushed_app_is_pushed(connect: Connect, app: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a PushedApp"):
        await resolve(clock.client.apps.push("weather", app))  # type: ignore[arg-type]

    assert handler.requests == []


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"text_blink_ms": 100, "text_fade_ms": 100}, "text_fade_ms"),
        ({"background_color": "#fff", "effect": "Fade"}, "background_color"),
    ],
)
async def test_a_refused_combination_is_found_when_the_request_is_made(
    connect: Connect, fields: dict[str, Any], message: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    # model_construct skips the checks of the model, as a change in place would.
    app = PushedApp.model_construct(text="Hi", **fields)

    with pytest.raises(ValueError, match=message):
        await _push(clock, app)

    assert handler.requests == []


async def test_a_failed_assignment_is_found_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    app = PushedApp(text="Hi", text_blink_ms=100)

    with pytest.raises(ValueError, match="text_fade_ms"):
        app.text_fade_ms = 100
    # The assignment is refused, but the value stays in the object.
    assert app.text_fade_ms == 100

    with pytest.raises(ValueError, match="text_fade_ms"):
        await _push(clock, app)

    assert handler.requests == []


async def test_a_content_removed_in_place_is_found_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    app = PushedApp(text="Hi")
    # Assigning an empty text is allowed, as the check is made for the request.
    app.text = ""

    with pytest.raises(ValueError, match="something to show"):
        await _push(clock, app)

    assert handler.requests == []


async def test_a_change_in_place_is_found_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    chart: list[Any] = [1, 2]
    app = PushedApp.model_construct(bar_chart=chart)
    chart.append("x")

    with pytest.raises(ValueError, match="invalid value"):
        await _push(clock, app)

    assert handler.requests == []


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_one_path_segment(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push(clock, name=name)
    await _delete(clock, name)

    assert _sent(handler.requests) == [
        ("PUT", b"/api/v1/apps/pushed/" + name.encode()),
        ("DELETE", b"/api/v1/apps/" + name.encode()),
    ]


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_is_not_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"name"):
        await _push(clock, name=name)
    with pytest.raises(ValueError, match=r"name"):
        await _delete(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _push(clock, name=name)
    with pytest.raises(ValueError, match="must be a str"):
        await _delete(clock, name)

    assert handler.requests == []


async def test_the_name_is_checked_before_the_app(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="name"):
        await _push(clock, PushedApp(), name="a b")


async def test_a_delete_sends_no_body(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.delete("weather")  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


def test_the_builders_make_plain_operations() -> None:
    push = push_app("weather", PushedApp(text="Hi"))
    delete = delete_app("weather")

    assert (push.method, push.path) == ("PUT", "/api/v1/apps/pushed/weather")
    assert push.requires is None
    assert (delete.method, delete.path) == ("DELETE", "/api/v1/apps/weather")
    assert delete.requires is None


@_both_calls
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (405, "methodNotAllowed", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
    ],
)
async def test_error_answer_raises(
    connect: Connect,
    call: _Call,
    method: str,
    path: bytes,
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
    assert _sent(handler.requests) == [(method, path)]


async def test_a_refused_value_names_its_field(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(422, "validationFailed")))

    with pytest.raises(InvalidValueError) as caught:
        await _push(clock)

    assert caught.value.field == "name"


async def test_a_full_clock_is_not_a_missing_save(connect: Connect) -> None:
    handler = _Clock(error_answer(507, "insufficientStorage"))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _push(clock)

    assert not isinstance(caught.value, NotPersistedError)
    assert caught.value.status == 507
    assert len(handler.requests) == 1


@_both_calls
async def test_a_call_is_retried_while_the_clock_is_busy(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await call(clock)

    assert _sent(handler.requests) == [(method, path)] * 2
    assert len(clock.sleeps) == 1


@_both_calls
async def test_a_busy_clock_is_given_up_on(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await call(clock)

    assert _sent(handler.requests) == [(method, path)] * 3


@_both_calls
@pytest.mark.parametrize("content", [b"", b"<html></html>", b"[]", b'{"ok":false}'])
async def test_an_invalid_answer_raises(
    connect: Connect, call: _Call, method: str, path: bytes, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await call(clock)


def _app_of_size(size: int) -> PushedApp:
    """Return an app whose body has exactly ``size`` bytes."""
    return PushedApp(text="a" * (size - len(b'{"text":""}')))


async def test_a_body_at_the_small_limit_is_sent(connect: Connect) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await _push(clock, _app_of_size(SMALL_LIMIT))

    # A body that fits every platform is sent without asking for the platform.
    (request,) = handler.requests
    assert request.url.raw_path == b"/api/v1/apps/pushed/weather"
    assert len(request.read()) == SMALL_LIMIT


async def test_a_body_above_the_small_limit_is_refused(connect: Connect) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _push(clock, _app_of_size(SMALL_LIMIT + 1))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]


async def test_a_body_above_the_small_limit_is_sent_to_a_large_clock(
    connect: Connect,
) -> None:
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    await _push(clock, _app_of_size(SMALL_LIMIT + 1))

    assert len(handler.requests[1].read()) == SMALL_LIMIT + 1


async def test_a_body_above_two_mebibytes_is_refused(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _push(clock, PushedApp(text="a" * LARGE_LIMIT))

    assert handler.requests == []
