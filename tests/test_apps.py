"""Tests for the app methods of both clients."""

import base64
from collections.abc import Awaitable, Callable, Sequence
from datetime import timedelta
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AppInfo,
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
from awtrixng._requests.apps import delete_app, list_apps, push_app, push_apps
from awtrixng._requests.limits import LARGE_LIMIT, SMALL_LIMIT
from tests.answers import (
    APP_LIST,
    BUILTIN_APP,
    ESP32_CAPABILITIES,
    PUSHED_APP,
    TC002_CAPABILITIES,
)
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
    ({"text": "Hi", "progress": -1}, b'{"text":"Hi","progress":-1}'),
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
    {"progress": -5},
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


_TWO = object()


async def _push_many(clock: Driver, apps: Any = _TWO, name: Any = "stocks") -> None:
    if apps is _TWO:
        apps = [PushedApp(text="a"), PushedApp(text="b")]
    await resolve(clock.client.apps.push_many(name, apps))


_Call = Callable[[Driver], Awaitable[None]]


async def _push_text(clock: Driver) -> None:
    await _push(clock)


async def _delete_weather(clock: Driver) -> None:
    await _delete(clock)


async def _push_two(clock: Driver) -> None:
    await _push_many(clock)


# Each call, with the method and the path of its request.
_both_calls = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_push_text, "PUT", b"/api/v1/apps/pushed/weather", id="push"),
        pytest.param(_delete_weather, "DELETE", b"/api/v1/apps/weather", id="delete"),
        pytest.param(_push_two, "PUT", b"/api/v1/apps/pushed/stocks", id="push-many"),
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
    many = push_apps("stocks", [PushedApp(text="Hi")])

    assert (push.method, push.path) == ("PUT", "/api/v1/apps/pushed/weather")
    assert push.requires is None
    assert (delete.method, delete.path) == ("DELETE", "/api/v1/apps/weather")
    assert delete.requires is None
    assert (many.method, many.path) == ("PUT", "/api/v1/apps/pushed/stocks")
    assert many.requires is None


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
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _push(clock, PushedApp(text="a" * LARGE_LIMIT))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]


_MANY = [PushedApp(text="a"), PushedApp(text="b", lifetime_ms=1000)]


async def test_several_apps_are_pushed_as_a_list(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.push_many("stocks", _MANY)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/apps/pushed/stocks"
    assert request.read() == _MANY_BODY
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


_MANY_BODY = b'[{"text":"a"},{"text":"b","lifetimeMs":1000}]'


@pytest.mark.parametrize("apps", [tuple(_MANY), list(_MANY)])
async def test_a_sequence_is_sent_in_its_order(
    connect: Connect, apps: Sequence[PushedApp]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push_many(clock, apps)

    (request,) = handler.requests
    assert request.read() == _MANY_BODY


async def test_the_order_of_a_sequence_is_kept(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push_many(clock, [_MANY[1], _MANY[0]])

    (request,) = handler.requests
    assert request.read() == b'[{"text":"b","lifetimeMs":1000},{"text":"a"}]'


async def test_one_app_is_still_a_list(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push_many(clock, [PushedApp(text="a")])

    (request,) = handler.requests
    assert request.read() == b'[{"text":"a"}]'


@pytest.mark.parametrize("fields", _WITHOUT_CONTENT)
async def test_an_app_without_content_is_refused_in_a_list(
    connect: Connect, fields: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"app 1: .*something to show"):
        await _push_many(clock, [PushedApp(text="a"), PushedApp(**fields)])

    assert handler.requests == []


@pytest.mark.parametrize(
    "apps",
    [
        [],
        (),
        "text",
        b"text",
        PushedApp(text="a"),
        None,
        1,
        {"a": PushedApp(text="a")},
        (app for app in [PushedApp(text="a")]),
    ],
)
async def test_something_but_a_sequence_of_apps_is_refused(
    connect: Connect, apps: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="apps must"):
        await _push_many(clock, apps)

    assert handler.requests == []


@pytest.mark.parametrize("element", _NO_APPS)
async def test_an_element_that_is_no_pushed_app_is_refused(
    connect: Connect, element: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="app 1: an app must be a PushedApp"):
        await _push_many(clock, [PushedApp(text="a"), element])

    assert handler.requests == []


async def test_an_element_is_checked_again_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    changed = PushedApp.model_construct(text="a", text_blink_ms=1, text_fade_ms=1)

    with pytest.raises(ValueError, match=r"app 2: .*text_fade_ms"):
        await _push_many(clock, [PushedApp(text="a"), PushedApp(text="b"), changed])

    assert handler.requests == []


async def test_an_error_names_the_index_and_not_the_content(connect: Connect) -> None:
    clock = connect(_Clock())
    secret = "hunter2-in-the-text"
    changed = PushedApp.model_construct(text=secret, text_blink_ms=1, text_fade_ms=1)

    with pytest.raises(ValueError, match="app 0") as caught:
        await _push_many(clock, [changed])

    assert secret not in str(caught.value)


@pytest.mark.parametrize("name", _VALID_NAMES[:4])
async def test_the_name_of_a_list_is_one_path_segment(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push_many(clock, [PushedApp(text="a")], name)

    assert _sent(handler.requests) == [("PUT", b"/api/v1/apps/pushed/" + name.encode())]


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_of_a_list_is_not_sent(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"name"):
        await _push_many(clock, name=name)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_of_a_list_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _push_many(clock, name=name)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("length", "count", "accepted"),
    [
        (32, 1, False),
        (31, 1, True),
        (31, 10, True),
        (31, 11, False),
        (30, 11, True),
        (30, 101, False),
        (29, 101, True),
        (1, 50, True),
        (32, 50, False),
    ],
)
async def test_the_longest_name_of_a_list_has_at_most_32_characters(
    connect: Connect, length: int, count: int, accepted: bool
) -> None:
    handler = _Clock()
    clock = connect(handler)
    apps = [PushedApp(text="a")] * count

    if accepted:
        await _push_many(clock, apps, "n" * length)
        assert len(handler.requests) == 1
    else:
        with pytest.raises(ValueError, match="too long") as caught:
            await _push_many(clock, apps, "n" * length)
        assert "n" * length in str(caught.value)
        assert "cannot be deleted" in str(caught.value)
        assert handler.requests == []


async def test_a_full_clock_stores_no_list(connect: Connect) -> None:
    handler = _Clock(error_answer(507, "insufficientStorage"))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _push_many(clock, [PushedApp(text="a")] * 3)

    assert not isinstance(caught.value, NotPersistedError)
    assert len(handler.requests) == 1


async def test_a_refused_app_of_the_clock_names_its_field(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(422, "validationFailed")))

    with pytest.raises(InvalidValueError) as caught:
        await _push_many(clock)

    assert caught.value.field == "name"


def _list_of_size(size: int) -> list[PushedApp]:
    """Return a list of apps whose body has exactly ``size`` bytes."""
    return [PushedApp(text="a" * (size - len(b'[{"text":""}]')))]


async def test_a_list_at_the_small_limit_is_sent(connect: Connect) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await _push_many(clock, _list_of_size(SMALL_LIMIT))

    (request,) = handler.requests
    assert len(request.read()) == SMALL_LIMIT


async def test_a_list_above_the_small_limit_is_refused_on_a_small_clock(
    connect: Connect,
) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _push_many(clock, _list_of_size(SMALL_LIMIT + 1))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]


async def test_a_list_above_the_small_limit_is_sent_to_a_large_clock(
    connect: Connect,
) -> None:
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    await _push_many(clock, _list_of_size(SMALL_LIMIT + 1))

    assert len(handler.requests[1].read()) == SMALL_LIMIT + 1


async def test_a_list_above_two_mebibytes_is_refused(connect: Connect) -> None:
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _push_many(clock, _list_of_size(LARGE_LIMIT + 1))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]


async def _list(clock: Driver) -> list[AppInfo]:
    return await resolve(clock.client.apps.list())


async def test_the_apps_are_read_with_a_get(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json=[BUILTIN_APP]))
    clock = connect(handler, **_LOGIN)

    await _list(clock)

    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/apps"
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_the_apps_are_returned_in_the_order_of_the_clock(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json=APP_LIST)))

    apps = await _list(clock)

    assert type(apps) is list
    assert all(type(app) is AppInfo for app in apps)
    assert [app.name for app in apps] == [entry["name"] for entry in APP_LIST]
    assert apps[0].origin == PUSHED_APP["origin"]
    assert apps[1].present is False
    assert apps[1].origin is None


async def test_a_list_without_apps_is_valid(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json=[])))

    assert await _list(clock) == []


async def test_no_capabilities_are_asked_for_the_list(connect: Connect) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    handler.answers = [httpx.Response(200, json=[BUILTIN_APP])]
    clock = connect(handler)

    await _list(clock)

    assert _sent(handler.requests) == [("GET", b"/api/v1/apps")]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"{}",
        b'{"apps":[]}',
        b'{"ok":true}',
        b"[1]",
        b'["Time"]',
        b"[null]",
        b"[[]]",
    ],
)
async def test_an_invalid_list_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _list(clock)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_of_the_list_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _list(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [("GET", b"/api/v1/apps")]


async def test_the_list_is_retried_while_the_clock_is_busy(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), httpx.Response(200, json=[]))
    clock = connect(handler)

    assert await _list(clock) == []

    assert _sent(handler.requests) == [("GET", b"/api/v1/apps")] * 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on_for_the_list(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _list(clock)

    assert _sent(handler.requests) == [("GET", b"/api/v1/apps")] * 3


def test_the_builder_of_the_list_makes_a_plain_operation() -> None:
    operation = list_apps()

    assert (operation.method, operation.path) == ("GET", "/api/v1/apps")
    assert operation.requires is None
    assert operation.content is None
