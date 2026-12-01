"""Code as a user of the library writes it. mypy must accept all of it.

It follows the example of section 3.3 of the feature specification as far as
its classes exist. Until the library has a Notification, a stand-in with some of
its fields takes its place. The tests also run this code.
"""

from datetime import timedelta
from typing import Literal, assert_type

import httpx
from pydantic import SecretStr, TypeAdapter

from awtrixng import (
    AppName,
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    ColorValue,
    DeviceState,
    DurationValue,
    Hsv,
    MelodyName,
    Mp3Name,
    RequestModel,
    ResponseModel,
    SecretValue,
)


class Notification(RequestModel):
    """Stand-in for the notification of the example."""

    text: str | None = None
    icon: str | None = None
    text_color: ColorValue | Literal["palette"] | None = None
    chart_colors: list[ColorValue] | None = None
    duration_ms: DurationValue | None = None
    hold: bool | None = None
    name: str | None = None


class Login(RequestModel):
    """Stand-in for a request with a secret."""

    username: str | None = None
    password: SecretValue | None = None


class State(ResponseModel):
    """Stand-in for an answer with a color."""

    text_color: Color
    chart_colors: list[Color] | None = None


class Selection(RequestModel):
    """Stand-in for a request with names."""

    app: AppName | None = None
    melody: MelodyName | None = None
    mp3: Mp3Name | None = None


def open_clock() -> None:
    with AwtrixClient("awtrix.local", username="admin", password="secret") as clock:
        assert_type(clock, AwtrixClient)


def open_clock_with_all_options(transport: httpx.BaseTransport) -> None:
    clock = AwtrixClient(
        "http://awtrix.local",
        port=8080,
        username="admin",
        password=SecretStr("secret"),
        timeout=5,
        upload_timeout=60.0,
        max_retries=0,
        allow_web_ui_routes=True,
        transport=transport,
    )
    clock.close()


async def open_async_clock() -> None:
    async with AsyncAwtrixClient(
        "awtrix.local", username="admin", password="secret"
    ) as clock:
        assert_type(clock, AsyncAwtrixClient)


async def open_async_clock_with_all_options(
    transport: httpx.AsyncBaseTransport,
) -> None:
    clock = AsyncAwtrixClient(
        "http://awtrix.local",
        port=8080,
        username="admin",
        password=SecretStr("secret"),
        timeout=5,
        upload_timeout=60.0,
        max_retries=0,
        allow_web_ui_routes=True,
        transport=transport,
    )
    await clock.aclose()


def current_app(clock: AwtrixClient) -> str | None:
    state = clock.device.state()
    assert_type(state, DeviceState)
    assert_type(clock.device.version(), str)
    return state.current_app


async def current_app_of_async_clock(clock: AsyncAwtrixClient) -> str | None:
    state = await clock.device.state()
    assert_type(state, DeviceState)
    assert_type(await clock.device.version(), str)
    return state.current_app


def doorbell() -> Notification:
    return Notification(
        text="Doorbell",
        icon="1234",
        text_color="#FF0000",
        hold=True,
        name="doorbell",
    )


def colors_as_arguments() -> list[Notification]:
    rgb_list: list[int] = [255, 0, 0]
    rgb_tuple = (255, 0, 0)
    hsv_list: list[int | str] = ["HSV", 0, 100, 100]
    return [
        Notification(text_color="#FF0000"),
        Notification(text_color="FF0000"),
        Notification(text_color="#F00"),
        Notification(text_color="F00"),
        Notification(text_color=0xFF0000),
        Notification(text_color=Color(255, 0, 0)),
        Notification(text_color=[255, 0, 0]),
        Notification(text_color=(255, 0, 0)),
        Notification(text_color=rgb_list),
        Notification(text_color=rgb_tuple),
        Notification(text_color=Hsv(0, 100, 100)),
        Notification(text_color=["HSV", 0, 100, 100]),
        Notification(text_color=hsv_list),
        Notification(text_color="palette"),
    ]


def colors_in_a_list() -> Notification:
    return Notification(
        chart_colors=[
            "#FF0000",
            0xFF0000,
            Color(255, 0, 0),
            Hsv(0, 100, 100),
            [255, 0, 0],
            (255, 0, 0),
            ["HSV", 0, 100, 100],
        ]
    )


def colors_by_assignment() -> Notification:
    notification = Notification()
    notification.text_color = "#FF0000"
    notification.text_color = 0xFF0000
    notification.text_color = Color(255, 0, 0)
    notification.text_color = Hsv(0, 100, 100)
    notification.text_color = (255, 0, 0)
    notification.text_color = ["HSV", 0, 100, 100]
    notification.text_color = [255, 0, 0]
    return notification


def durations() -> list[Notification]:
    assigned = Notification()
    assigned.duration_ms = timedelta(seconds=10)
    return [
        Notification(duration_ms=10_000),
        Notification(duration_ms=timedelta(seconds=10)),
        assigned,
    ]


def logins() -> list[Login]:
    assigned = Login()
    assigned.password = "secret"
    return [
        Login(password="secret"),
        Login(password=SecretStr("secret")),
        assigned,
    ]


def read_color(state: State) -> str:
    return state.text_color.to_hex()


def reuse_color(state: State) -> Notification:
    return Notification(text_color=state.text_color)


def reuse_color_list(state: State) -> Notification:
    notification = Notification()
    if state.chart_colors is not None:
        # The new list is needed, as a list[Color] is no list[ColorValue].
        notification.chart_colors = [*state.chart_colors]
    return notification


def names(app: str) -> Selection:
    return Selection(app=app, melody="doorbell", mp3="chime")


def checked_app_name(name: str) -> AppName:
    return TypeAdapter(AppName).validate_python(name)
