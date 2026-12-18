"""Tests for the notification methods of both clients."""

import base64
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    Notification,
    NotPersistedError,
    Sound,
    UnavailableError,
)
from awtrixng._requests.notifications import dismiss_notification, send_notification
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
# What is neither a name nor None.
_NO_NAMES: list[object] = [True, False, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
# A notification of each kind of content that the clock showed as something.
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
    ({"sound": "ding"}, b'{"sound":"ding"}'),
    ({"sound": Sound.track(3)}, b'{"sound":{"track":3}}'),
]
# What the clock took and showed as a blank screen.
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
    {"sound": ""},
    {"sound": None},
    {"text": "", "icon": "", "icons": [], "effect": "", "sound": ""},
    # What only says how a notification is handled.
    {"name": "door"},
    {"hold": True},
    {"stack": False},
    {"wakeup": True},
    {"duration_ms": 5000},
    {"repeat": 2},
    {"name": "door", "hold": True, "stack": True, "wakeup": True, "duration_ms": 1},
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


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


async def _send(clock: Driver, notification: Any = None) -> None:
    if notification is None:
        notification = Notification(text="Hi")
    await resolve(clock.client.notifications.send(notification))


async def _dismiss(clock: Driver, name: str | None = None) -> None:
    await resolve(clock.client.notifications.dismiss(name))


_Call = Callable[[Driver], Awaitable[None]]


async def _send_text(clock: Driver) -> None:
    await _send(clock)


async def _dismiss_door(clock: Driver) -> None:
    await _dismiss(clock, "door")


async def _dismiss_shown(clock: Driver) -> None:
    await _dismiss(clock)


# Each call, with the method and the path of its request.
_both_calls = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_send_text, "POST", b"/api/v1/notifications", id="send"),
        pytest.param(
            _dismiss_door, "DELETE", b"/api/v1/notifications/door", id="dismiss-name"
        ),
        pytest.param(
            _dismiss_shown, "DELETE", b"/api/v1/notifications/active", id="dismiss"
        ),
    ],
)


@pytest.mark.parametrize(
    "name", ["NotificationsResource", "AsyncNotificationsResource", "Notification"]
)
def test_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


async def test_a_notification_is_sent_as_json(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)
    notification = Notification(
        text="Doorbell", text_color="#f00", name="door", hold=True, sound="ding"
    )

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.notifications.send(notification)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/notifications"
    assert request.read() == (
        b'{"text":"Doorbell","textColor":"#FF0000","name":"door","hold":true,'
        b'"sound":"ding"}'
    )
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(("fields", "body"), _WITH_CONTENT)
async def test_content_is_sent(
    connect: Connect, fields: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _send(clock, Notification(**fields))

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize("fields", _WITHOUT_CONTENT)
async def test_a_notification_without_content_is_refused(
    connect: Connect, fields: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="something to show or play"):
        await _send(clock, Notification(**fields))

    assert handler.requests == []


@pytest.mark.parametrize("progress", [-1, -(2**31)])
async def test_a_negative_progress_alone_is_refused(
    connect: Connect, progress: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="something to show or play"):
        await _send(clock, Notification(progress=progress))

    assert handler.requests == []


@pytest.mark.parametrize(
    ("fields", "body"),
    [
        ({"text": "Hi"}, b'{"text":"Hi","progress":-1}'),
        ({"sound": "ding"}, b'{"progress":-1,"sound":"ding"}'),
    ],
)
async def test_a_negative_progress_is_sent_with_other_content(
    connect: Connect, fields: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _send(clock, Notification(progress=-1, **fields))

    (request,) = handler.requests
    assert request.read() == body


async def test_the_fields_that_count_are_named(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="text, icon, icons") as caught:
        await _send(clock, Notification())

    assert "sound" in str(caught.value)
    assert "line_chart, progress (0 or more), draw" in str(caught.value)


@pytest.mark.parametrize("value", [None, "text", {"text": "Hi"}, 1, Notification])
async def test_only_a_notification_is_sent(connect: Connect, value: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a Notification"):
        await resolve(clock.client.notifications.send(value))  # type: ignore[arg-type]

    assert handler.requests == []


async def test_a_payload_is_not_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a Notification"):
        await resolve(
            clock.client.notifications.send(awtrixng.Payload(text="Hi"))  # type: ignore[arg-type]
        )

    assert handler.requests == []


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"text_blink_ms": 100, "text_fade_ms": 100}, "text_fade_ms"),
        ({"background_color": "#fff", "effect": "Fade"}, "background_color"),
        ({"sound": Sound.station("jazz")}, "station"),
    ],
)
async def test_a_refused_combination_is_found_when_the_request_is_made(
    connect: Connect, fields: dict[str, Any], message: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    # model_construct skips the checks of the model, as a change in place would.
    notification = Notification.model_construct(text="Hi", **fields)

    with pytest.raises(ValueError, match=message):
        await _send(clock, notification)

    assert handler.requests == []


async def test_a_failed_assignment_is_found_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    notification = Notification(text="Hi", text_blink_ms=100)

    with pytest.raises(ValueError, match="text_fade_ms"):
        notification.text_fade_ms = 100
    # The assignment is refused, but the value stays in the object.
    assert notification.text_fade_ms == 100

    with pytest.raises(ValueError, match="text_fade_ms"):
        await _send(clock, notification)

    assert handler.requests == []


async def test_a_change_in_place_is_found_when_the_request_is_made(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    chart: list[Any] = [1, 2]
    notification = Notification.model_construct(bar_chart=chart)
    chart.append("x")

    with pytest.raises(ValueError, match="invalid value"):
        await _send(clock, notification)

    assert handler.requests == []


async def test_the_doorbell_of_the_specification_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _send(
        clock,
        Notification(
            text="Doorbell",
            text_color="#FF0000",
            icon="1234",
            name="doorbell",
            hold=True,
            sound=Sound.rtttl("d:d=4,o=5,b=120:c,e,g"),
        ),
    )
    await _dismiss(clock, "doorbell")

    send, dismiss = handler.requests
    assert send.read() == (
        b'{"text":"Doorbell","textColor":"#FF0000","icon":"1234",'
        b'"name":"doorbell","hold":true,'
        b'"sound":{"rtttl":"d:d=4,o=5,b=120:c,e,g"}}'
    )
    assert _sent([dismiss]) == [("DELETE", b"/api/v1/notifications/doorbell")]


async def test_the_shown_notification_is_dismissed(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.notifications.dismiss()  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/notifications/active"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    ("name", "path"),
    [
        ("door", b"/api/v1/notifications/door"),
        ("Active", b"/api/v1/notifications/Active"),
        ("active ", b"/api/v1/notifications/active%20"),
        (" active", b"/api/v1/notifications/%20active"),
        ("a b", b"/api/v1/notifications/a%20b"),
        ("a%20b", b"/api/v1/notifications/a%2520b"),
        ("a?b#c", b"/api/v1/notifications/a%3Fb%23c"),
        ("a\\b", b"/api/v1/notifications/a%5Cb"),
        ("ä", b"/api/v1/notifications/%C3%A4"),
        ("a\tb", b"/api/v1/notifications/a%09b"),
        ("a\x00b", b"/api/v1/notifications/a%00b"),
        (" ", b"/api/v1/notifications/%20"),
        ("..a", b"/api/v1/notifications/..a"),
        ("x" * 100, b"/api/v1/notifications/" + b"x" * 100),
    ],
)
async def test_a_name_is_one_encoded_segment(
    connect: Connect, name: str, path: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _dismiss(clock, name)

    assert _sent(handler.requests) == [("DELETE", path)]


@pytest.mark.parametrize(
    "name", ["", "active", ".", "..", "/", "a/b", "a\nb", "a\rb", "\n"]
)
async def test_a_name_that_cannot_be_dismissed_is_refused(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"name|active|slash"):
        await _dismiss(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await resolve(clock.client.notifications.dismiss(name))  # type: ignore[arg-type]

    assert handler.requests == []


def test_the_builders_make_plain_operations() -> None:
    send = send_notification(Notification(text="Hi"))
    dismiss = dismiss_notification()

    assert (send.method, send.path) == ("POST", "/api/v1/notifications")
    assert send.requires is None
    assert (dismiss.method, dismiss.path) == (
        "DELETE",
        "/api/v1/notifications/active",
    )
    assert dismiss.requires is None


@_both_calls
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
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
    # Not followed by a read of the capabilities, also after a 404.
    assert _sent(handler.requests) == [(method, path)]


async def test_a_refused_value_names_its_field(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(422, "validationFailed")))

    with pytest.raises(InvalidValueError) as caught:
        await _send(clock)

    assert caught.value.field == "name"


async def test_a_full_queue_is_not_a_missing_save(connect: Connect) -> None:
    handler = _Clock(error_answer(507, "insufficientStorage"))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _send(clock)

    assert not isinstance(caught.value, NotPersistedError)
    assert caught.value.status == 507
    assert len(handler.requests) == 1


async def test_an_unknown_name_is_one_request(connect: Connect) -> None:
    handler = _Clock(error_answer(404, "notFound"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _dismiss(clock, "nobody")

    assert _sent(handler.requests) == [("DELETE", b"/api/v1/notifications/nobody")]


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
