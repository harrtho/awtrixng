"""Tests for a layout in a pushed app and in a notification, on both clients."""

import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from awtrixng import (
    InvalidValueError,
    Layout,
    LayoutBox,
    LayoutRegion,
    Notification,
    Payload,
    PushedApp,
    UnsupportedFeatureError,
)
from awtrixng._requests.apps import push_app, push_apps
from awtrixng._requests.notifications import send_notification
from awtrixng.models.base import _wire_dump
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
_REFUSED = [ESP32_CAPABILITIES, _ESP32S3]
_ALLOWED = [TC002_CAPABILITIES, LINUX_CAPABILITIES, _NEWER]
_ALLOWED_IDS = ["tc002", "linux", "unknown"]
_LAYOUT_SENT = {
    "version": 1,
    "regions": [{"id": "a", "box": [0, 0, 52, 16], "text": "Hi"}],
}


def _layout() -> Layout:
    return Layout(
        regions=[
            LayoutRegion(
                id="a", box=LayoutBox(x=0, y=0, width=52, height=16), text="Hi"
            )
        ]
    )


class _Clock:
    """A handler that answers the capabilities and every other request in turn."""

    def __init__(
        self,
        *answers: httpx.Response,
        capabilities: dict[str, Any] = LINUX_CAPABILITIES,
    ) -> None:
        self.capabilities = capabilities
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _push(clock: Driver, app: PushedApp) -> None:
    await resolve(clock.client.apps.push("door", app))


async def _push_many(clock: Driver, app: PushedApp) -> None:
    await resolve(clock.client.apps.push_many("door", [PushedApp(text="a"), app]))


async def _notify(clock: Driver, app: PushedApp) -> None:
    await resolve(clock.client.notifications.send(Notification(**_fields(app))))


def _fields(app: PushedApp) -> dict[str, Any]:
    return {name: getattr(app, name) for name in app.model_fields_set}


_Send = Callable[[Driver, PushedApp], Awaitable[None]]
_ALL_SENDS = pytest.mark.parametrize(
    ("send", "method", "path"),
    [
        pytest.param(_push, "PUT", "/api/v1/apps/pushed/door", id="push"),
        pytest.param(_push_many, "PUT", "/api/v1/apps/pushed/door", id="push_many"),
        pytest.param(_notify, "POST", "/api/v1/notifications", id="notification"),
    ],
)


# The payload.


def test_a_layout_is_the_last_field_of_the_payload() -> None:
    assert list(Payload.model_fields)[-1] == "layout"
    assert Payload.model_fields["layout"].alias == "layout"


def test_a_layout_alone_is_sent_and_counts_as_content() -> None:
    app = PushedApp(layout=_layout())
    notification = Notification(layout=_layout())

    assert _wire_dump(app) == {"layout": _LAYOUT_SENT}
    assert push_app("door", app).json_body == {"layout": _LAYOUT_SENT}
    assert send_notification(notification).json_body == {"layout": _LAYOUT_SENT}


@pytest.mark.parametrize(
    "values",
    [
        {"duration_ms": 3000},
        {"repeat": 2},
        {"duration_ms": 3000, "repeat": 0},
    ],
)
def test_the_duration_and_the_repeat_go_with_a_layout(values: dict[str, Any]) -> None:
    body = _wire_dump(Payload(layout=_layout(), **values))

    assert set(body) == {"layout", *(_wire(name) for name in values)}


def _wire(name: str) -> str:
    return Payload.model_fields[name].alias or name


def test_the_options_of_a_pushed_app_and_a_notification_go_with_a_layout() -> None:
    app = PushedApp(layout=_layout(), lifetime_ms=1000, lifetime_expiry="mark")
    notification = Notification(
        layout=_layout(), name="n", hold=True, stack=False, wakeup=True
    )

    assert _wire_dump(app)["lifetimeExpiry"] == "mark"
    assert set(_wire_dump(notification)) == {
        "layout",
        "name",
        "hold",
        "stack",
        "wakeup",
    }


@pytest.mark.parametrize(
    "values",
    [
        {"text": "Hi"},
        {"text": ""},
        {"icon": "lamp"},
        {"icons": []},
        {"progress": 0},
        {"bar_chart": [1]},
        {"line_chart": [1]},
        {"draw": []},
        {"scroll": "loop"},
        {"effect": "Plasma"},
        {"overlay": "rain"},
        {"background_color": "#000"},
        {"palette": "Ocean"},
        {"palette": None},
        {"text_color": "#fff"},
        {"font": "small"},
        {"text_in_front": False},
    ],
)
def test_other_fields_beside_a_layout_are_refused(values: dict[str, Any]) -> None:
    name = next(iter(values))

    with pytest.raises(
        ValidationError, match=f"layout cannot be set together with {name}"
    ):
        PushedApp(layout=_layout(), **values)
    with pytest.raises(ValidationError, match="layout cannot be set together"):
        Notification(layout=_layout(), **values)
    with pytest.raises(ValidationError, match="layout cannot be set together"):
        Payload(**values, layout=_layout())


def test_the_message_names_the_fields_in_order_and_not_their_values() -> None:
    with pytest.raises(ValidationError) as caught:
        Payload(layout=_layout(), text="secret-text", icon="secret-icon")

    assert "together with icon, text" in str(caught.value)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize(
    ("model", "allowed"),
    [
        (Payload, "duration_ms, repeat"),
        (PushedApp, "duration_ms, repeat, lifetime_ms, lifetime_expiry"),
        (Notification, "duration_ms, repeat, name, hold, stack, wakeup, sound"),
    ],
)
def test_the_message_names_the_fields_that_may_stand_beside_a_layout(
    model: type[Payload], allowed: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        model(layout=_layout(), text="secret-text")

    message = caught.value.errors()[0]["msg"]
    assert message.endswith(f"beside a layout except {allowed}")
    assert "secret" not in message
    assert "secret" not in str(caught.value)


def test_assignments_and_copies_are_checked() -> None:
    app = PushedApp(layout=_layout())

    with pytest.raises(ValidationError, match="layout cannot be set together"):
        app.text = "Hi"
    with pytest.raises(ValidationError, match="layout cannot be set together"):
        PushedApp(layout=_layout()).model_copy(update={"effect": "Fade"})
    with pytest.raises(ValidationError, match="layout cannot be set together"):
        PushedApp(text="Hi").model_copy(update={"layout": _layout()})
    with pytest.raises(ValidationError, match="layout cannot be set together"):
        PushedApp(text="Hi").layout = _layout()
    assert PushedApp(layout=_layout()).model_copy(update={"repeat": 3}).repeat == 3


def test_a_layout_replaces_a_text_by_a_copy_that_drops_it() -> None:
    plain = PushedApp(text="Hi", duration_ms=5)
    fields = {n: v for n, v in _fields(plain).items() if n != "text"}

    assert _wire_dump(PushedApp(**fields, layout=_layout())) == {
        "durationMs": 5,
        "layout": _LAYOUT_SENT,
    }


def test_none_is_refused_for_a_layout() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        PushedApp(layout=None)
    with pytest.raises(ValidationError, match="None is not allowed"):
        Notification().layout = None


def test_a_payload_that_was_changed_without_validation_cannot_be_sent() -> None:
    app = PushedApp.model_construct(layout=_layout(), text="Hi")

    with pytest.raises(ValueError, match="layout cannot be set together"):
        push_app("door", app)
    with pytest.raises(ValueError, match="layout cannot be set together"):
        send_notification(Notification.model_construct(layout=_layout(), text="Hi"))


def test_a_layout_that_was_changed_in_place_cannot_be_sent() -> None:
    layout = _layout()
    app = PushedApp(layout=layout)
    layout.regions.append(layout.regions[0])  # type: ignore[attr-defined]

    with pytest.raises(ValueError, match="invalid value"):
        push_app("door", app)


def test_a_deep_copy_of_a_payload_with_a_layout_is_independent() -> None:
    app = PushedApp(layout=_layout())
    copied = app.model_copy(deep=True)
    assert app.layout is not None
    app.layout.regions.append(app.layout.regions[0])  # type: ignore[attr-defined]

    assert _wire_dump(copied) == {"layout": _LAYOUT_SENT}


def test_a_pushed_app_with_a_layout_is_not_empty_for_a_request() -> None:
    assert push_app("door", PushedApp(layout=_layout())).requires is not None
    with pytest.raises(ValueError, match="layout"):
        push_app("door", PushedApp(duration_ms=3))


def test_the_message_for_an_empty_app_and_notification_names_the_layout() -> None:
    with pytest.raises(ValueError, match=r"overlay, layout$"):
        push_app("door", PushedApp())
    with pytest.raises(ValueError, match="overlay, layout, sound"):
        send_notification(Notification())


# The requests.


@_ALL_SENDS
async def test_the_body_holds_the_layout_with_the_key_order(
    connect: Connect, send: _Send, method: str, path: str
) -> None:
    handler = _Clock()
    clock = connect(handler)
    app = PushedApp(layout=_layout(), duration_ms=500, repeat=2)

    await send(clock, app)

    request = handler.sent[-1]
    assert (request.method, request.url.path) == (method, path)
    body = json.loads(request.content)
    body = body[-1] if isinstance(body, list) else body
    assert list(body) == ["durationMs", "repeat", "layout"]
    assert body["layout"] == _LAYOUT_SENT
    assert request.content.count(b'"version":1') == 1


@pytest.mark.parametrize("answer", _REFUSED, ids=["esp32", "esp32s3"])
@_ALL_SENDS
async def test_the_esp32_is_refused_with_the_request_for_the_capabilities_only(
    connect: Connect,
    send: _Send,
    method: str,
    path: str,
    answer: dict[str, Any],
) -> None:
    handler = _Clock(capabilities=answer)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await send(clock, PushedApp(layout=_layout()))

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "layouts"
    assert caught.value.platform == answer["platform"]["id"]
    assert str(caught.value) == (
        f"layouts is not supported on platform {answer['platform']['id']}"
    )


@pytest.mark.parametrize("answer", _ALLOWED, ids=_ALLOWED_IDS)
@_ALL_SENDS
async def test_the_other_platforms_are_sent_to(
    connect: Connect,
    send: _Send,
    method: str,
    path: str,
    answer: dict[str, Any],
) -> None:
    handler = _Clock(capabilities=answer)
    clock = connect(handler)

    await send(clock, PushedApp(layout=_layout()))

    assert handler.paths == [_CAPABILITIES, path]


@_ALL_SENDS
async def test_a_request_without_a_layout_reads_no_capabilities(
    connect: Connect, send: _Send, method: str, path: str
) -> None:
    handler = _Clock(capabilities=ESP32_CAPABILITIES)
    clock = connect(handler)

    await send(clock, PushedApp(text="Hi"))

    assert handler.paths == [path]


async def test_the_platform_is_read_once_for_several_layouts(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _push(clock, PushedApp(layout=_layout()))
    await _push(clock, PushedApp(layout=_layout()))
    await _notify(clock, PushedApp(layout=_layout()))

    assert handler.paths.count(_CAPABILITIES) == 1
    assert len(handler.sent) == 3


async def test_a_layout_in_one_app_of_a_list_needs_the_platform(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _push_many(clock, PushedApp(layout=_layout()))

    assert handler.paths == [_CAPABILITIES]


async def test_a_list_without_a_layout_reads_no_capabilities(connect: Connect) -> None:
    handler = _Clock(capabilities=ESP32_CAPABILITIES)
    clock = connect(handler)

    await resolve(
        clock.client.apps.push_many("door", [PushedApp(text="a"), PushedApp(text="b")])
    )

    assert handler.paths == ["/api/v1/apps/pushed/door"]


def test_a_refused_app_in_a_list_is_named_by_its_index() -> None:
    bad = PushedApp.model_construct(layout=_layout(), text="Hi")

    with pytest.raises(ValueError, match=r"app 1: .*layout cannot be set") as caught:
        push_apps("door", [PushedApp(text="a"), bad])

    assert "Hi" not in str(caught.value)


@_ALL_SENDS
async def test_a_422_for_a_layout_is_read_with_its_field(
    connect: Connect, send: _Send, method: str, path: str
) -> None:
    answer = httpx.Response(
        422,
        json={
            "error": {
                "code": "validationFailed",
                "message": "outside the display",
                "field": "layout.regions.a.box",
            }
        },
    )
    handler = _Clock(answer)
    clock = connect(handler)

    with pytest.raises(InvalidValueError) as caught:
        await send(clock, PushedApp(layout=_layout()))

    assert caught.value.status == 422
    assert caught.value.code == "validationFailed"
    assert caught.value.field == "layout.regions.a.box"
    assert "layout.regions.a.box" in str(caught.value)


async def test_a_422_leaves_the_cached_platform_in_place(connect: Connect) -> None:
    answer = httpx.Response(
        422,
        json={
            "error": {
                "code": "validationFailed",
                "message": "layout memory full",
                "field": "layout",
            }
        },
    )
    handler = _Clock(answer, ok_answer())
    clock = connect(handler)

    with pytest.raises(InvalidValueError):
        await _push(clock, PushedApp(layout=_layout()))
    await _push(clock, PushedApp(layout=_layout()))

    assert handler.paths.count(_CAPABILITIES) == 1
    assert len(handler.sent) == 2
