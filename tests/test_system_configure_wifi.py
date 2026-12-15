"""Tests for ``system.configure_wifi`` of both clients."""

import asyncio
import inspect
import json
import logging
from typing import Any, cast

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AuthenticationError,
    AwtrixClient,
    AwtrixError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidValueError,
    RequestTimeout,
)
from awtrixng._requests.system import wifi_setup_update
from awtrixng.aio import AsyncAwtrixClient
from awtrixng.client import AwtrixClient as SyncClient
from tests.answers import ESP32_CAPABILITIES, SYSTEM_LINUX, TC002_CAPABILITIES
from tests.clients import (
    AsyncDriver,
    Connect,
    Driver,
    Handler,
    error_answer,
    ok_answer,
    resolve,
)

_SYSTEM = "/api/v1/system"
_REBOOT = "/api/v1/device/reboot"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-7731-xq"
_PASSWORD = f"{_MARK}-wifi"
_LOGGERS = ("awtrixng", "httpx", "httpcore")


class _Clock:
    """A clock that answers the two requests and keeps what it was sent."""

    def __init__(self, put: Handler | None = None, reboot: Handler | None = None):
        self.put = put or (lambda request: httpx.Response(200, json=SYSTEM_LINUX))
        self.reboot = reboot or ok_answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _SYSTEM:
            return self.put(request)
        if request.url.path == _REBOOT:
            return self.reboot(request)
        return httpx.Response(404)

    @property
    def paths(self) -> list[tuple[str, str]]:
        return [(request.method, request.url.path) for request in self.requests]


def _body(request: httpx.Request) -> str:
    return request.content.decode()


async def _configure(clock: Driver, *arguments: Any, **keywords: Any) -> object:
    return await resolve(clock.client.system.configure_wifi(*arguments, **keywords))


async def test_the_values_are_put_and_then_the_clock_is_restarted(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _configure(clock, "net-a", _PASSWORD, hostname="kitchen")

    put, reboot = handler.requests
    assert result is None
    assert (put.method, put.url.raw_path, put.url.query) == (
        "PUT",
        b"/api/v1/system",
        b"",
    )
    assert put.headers["Content-Type"] == "application/json"
    assert _body(put) == (
        f'{{"wifiSsid":"net-a","wifiPass":"{_PASSWORD}","hostname":"kitchen"}}'
    )
    assert (reboot.method, reboot.url.raw_path) == ("POST", b"/api/v1/device/reboot")
    assert reboot.read() == b""
    assert "Content-Type" not in reboot.headers
    assert put.headers["Authorization"].startswith("Basic ")
    assert reboot.headers["Authorization"] == put.headers["Authorization"]


async def test_a_password_of_none_sends_no_wifi_pass(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", None, hostname="kitchen")

    assert _body(handler.requests[0]) == '{"wifiSsid":"net-a","hostname":"kitchen"}'


async def test_a_hostname_of_none_sends_no_hostname(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", _PASSWORD)

    assert (
        _body(handler.requests[0]) == f'{{"wifiSsid":"net-a","wifiPass":"{_PASSWORD}"}}'
    )


async def test_an_open_network_without_a_hostname_sends_only_the_name(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", None)

    assert _body(handler.requests[0]) == '{"wifiSsid":"net-a"}'


async def test_a_secret_str_is_sent_as_its_text(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", SecretStr(_PASSWORD))

    assert _PASSWORD in _body(handler.requests[0])


async def test_without_a_reboot_only_the_put_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", _PASSWORD, reboot=False)

    assert handler.paths == [("PUT", _SYSTEM)]


async def test_the_password_has_no_default(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(TypeError):
        await resolve(clock.client.system.configure_wifi("net-a"))  # type: ignore[call-arg]


async def test_the_hostname_and_the_reboot_are_keyword_only(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(TypeError):
        await resolve(
            clock.client.system.configure_wifi("net-a", None, "kitchen")  # type: ignore[call-arg]
        )


_LOCAL_ERRORS: list[tuple[tuple[Any, ...], dict[str, Any], str]] = [
    (("", None), {}, "ssid"),
    (("a" * 33, None), {}, "ssid"),
    (("ü" * 16 + "a", None), {}, "ssid"),
    ((5, None), {}, "ssid"),
    ((None, None), {}, "ssid"),
    ((b"net", None), {}, "ssid"),
    (("net-\ud800", None), {}, "ssid"),
    (("net-a", "pass\udc00"), {}, "password"),
    (("net-a", None), {"hostname": "a\ud800"}, "hostname"),
    (("net-a", ""), {}, "password"),
    (("net-a", SecretStr("")), {}, "password"),
    (("net-a", "**********"), {}, "password"),
    (("net-a", 5), {}, "password"),
    (("net-a", None), {"hostname": ""}, "hostname"),
    (("net-a", None), {"hostname": "bad.name"}, "hostname"),
    (("net-a", None), {"hostname": "bad name"}, "hostname"),
    (("net-a", None), {"hostname": "-bad"}, "hostname"),
    (("net-a", None), {"hostname": "bad-"}, "hostname"),
    (("net-a", None), {"hostname": "a" * 33}, "hostname"),
    (("net-a", None), {"hostname": 5}, "hostname"),
    (("net-a", None), {"reboot": 1}, "reboot"),
    (("net-a", None), {"reboot": "yes"}, "reboot"),
    (("net-a", None), {"reboot": None}, "reboot"),
    (("net-a", "p" * 1100), {}, "1024"),
]


@pytest.mark.parametrize(("arguments", "keywords", "named"), _LOCAL_ERRORS)
async def test_a_refused_argument_sends_nothing(
    connect: Connect, arguments: tuple[Any, ...], keywords: dict[str, Any], named: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=named) as caught:
        await _configure(clock, *arguments, **keywords)

    assert handler.requests == []
    assert caught.value.__cause__ is None
    assert "p" * 20 not in str(caught.value)


async def test_the_messages_of_the_refusals_hold_no_value(connect: Connect) -> None:
    clock = connect(_Clock())
    values = {
        "ssid": f"{_MARK}-" + "s" * 40,
        "hostname": f"{_MARK}_x",
        "password": "**********",
    }

    for name, value in values.items():
        arguments: dict[str, Any] = {"ssid": "net-a", "password": None}
        arguments[name] = value
        with pytest.raises(ValueError) as caught:
            await resolve(clock.client.system.configure_wifi(**arguments))
        assert _MARK not in str(caught.value)
        assert "**********" not in str(caught.value)

    with pytest.raises(ValueError) as caught:
        await _configure(clock, "net-a", None, reboot="yes-" + _MARK)
    assert _MARK not in str(caught.value)


async def test_a_refused_reboot_sends_nothing_even_with_good_values(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="reboot must be a bool"):
        await _configure(clock, "net-a", _PASSWORD, hostname="kitchen", reboot=_bad(1))

    assert handler.requests == []


def _bad(value: object) -> Any:
    return value


_FAILURES: list[tuple[Handler, type[Exception]]] = [
    (lambda request: error_answer(401, "unauthorized"), AuthenticationError),
    (lambda request: error_answer(403, "forbidden"), ForbiddenError),
    (lambda request: error_answer(422, "invalidValue"), InvalidValueError),
    (lambda request: error_answer(415, "unsupportedMediaType"), ApiError),
    (lambda request: error_answer(500, "internal"), ApiError),
]


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=request)


def _disconnect(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("closed", request=request)


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        *_FAILURES,
        (lambda request: error_answer(503, "serviceBusy"), DeviceBusyError),
        (_time_out, RequestTimeout),
        (_disconnect, ConnectionFailed),
    ],
)
async def test_no_restart_is_asked_for_after_a_failed_put(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    handler = _Clock(put=outcome)
    clock = connect(handler, max_retries=1)

    with pytest.raises(error):
        await _configure(clock, "net-a", _PASSWORD)

    assert {path for _, path in handler.paths} == {_SYSTEM}
    assert handler.paths.count(("PUT", _SYSTEM)) >= 1


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (lambda request: error_answer(401, "unauthorized"), AuthenticationError),
        (lambda request: error_answer(500, "internal"), ApiError),
        (_time_out, RequestTimeout),
        (_disconnect, ConnectionFailed),
    ],
)
async def test_a_failed_restart_raises_its_error_after_one_put(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    handler = _Clock(reboot=outcome)
    clock = connect(handler)

    with pytest.raises(error):
        await _configure(clock, "net-a", _PASSWORD)

    assert handler.paths == [("PUT", _SYSTEM), ("POST", _REBOOT)]


async def test_a_busy_clock_is_asked_again_for_each_request(connect: Connect) -> None:
    answers = {
        _SYSTEM: [
            error_answer(503, "serviceBusy"),
            httpx.Response(200, json=SYSTEM_LINUX),
        ],
        _REBOOT: [error_answer(503, "serviceBusy"), ok_answer()],
    }
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return answers[request.url.path].pop(0)

    clock = connect(handler)

    await _configure(clock, "net-a", _PASSWORD)

    assert paths == [_SYSTEM, _SYSTEM, _REBOOT, _REBOOT]
    assert len(clock.sleeps) == 2


class _Restarting(_Clock):
    """A clock that is an ESP32 until it has been told something, then a TC002."""

    def __init__(self) -> None:
        super().__init__()
        self.capabilities = ESP32_CAPABILITIES

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            self.requests.append(request)
            return httpx.Response(200, json=self.capabilities)
        if request.url.path == _SYSTEM:
            self.capabilities = TC002_CAPABILITIES
        return super().__call__(request)


@pytest.mark.parametrize("reboot", [True, False])
async def test_the_capabilities_are_dropped(connect: Connect, reboot: bool) -> None:
    handler = _Restarting()
    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())

    await _configure(clock, "net-a", _PASSWORD, reboot=reboot)
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()


async def test_the_capabilities_are_dropped_after_a_failed_put(
    connect: Connect,
) -> None:
    handler = _Restarting()
    handler.put = lambda request: error_answer(422, "invalidValue")
    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())

    with pytest.raises(InvalidValueError):
        await _configure(clock, "net-a", _PASSWORD)
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()


async def test_no_request_for_the_capabilities_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _configure(clock, "net-a", _PASSWORD)

    assert _CAPABILITIES not in {path for _, path in handler.paths}


async def test_nothing_is_returned_whatever_the_answers_hold(connect: Connect) -> None:
    clock = connect(
        _Clock(
            put=lambda request: httpx.Response(200, json={**SYSTEM_LINUX, "x": _MARK}),
            reboot=lambda request: httpx.Response(200, json={"ok": True, "x": _MARK}),
        )
    )

    assert await _configure(clock, "net-a", _PASSWORD) is None


def test_the_signature_is_the_same_for_both_clients() -> None:
    sync = inspect.signature(SyncClient("clock.invalid").system.configure_wifi)
    asynchronous = inspect.signature(
        AsyncAwtrixClient("clock.invalid").system.configure_wifi
    )

    assert str(sync) == str(asynchronous)
    assert list(sync.parameters) == ["ssid", "password", "hostname", "reboot"]
    assert sync.parameters["password"].default is inspect.Parameter.empty
    assert sync.parameters["hostname"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sync.parameters["reboot"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sync.parameters["hostname"].default is None
    assert sync.parameters["reboot"].default is True
    assert sync.return_annotation in (None, "None")


def test_only_the_method_of_the_async_client_is_a_coroutine_function() -> None:
    assert inspect.iscoroutinefunction(
        AsyncAwtrixClient("clock.invalid").system.configure_wifi
    )
    assert not inspect.iscoroutinefunction(
        AwtrixClient("clock.invalid").system.configure_wifi
    )


# What must not show a secret: a marker password that goes through every path.


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _echoing(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={**SYSTEM_LINUX, **json.loads(request.content)})


def _echoing_error(request: httpx.Request) -> httpx.Response:
    body = {"error": {"code": "echo", "message": request.content.decode()}}
    return httpx.Response(422, json=body)


def _chain(error: BaseException | None) -> list[BaseException]:
    chain: list[BaseException] = []
    while error is not None and error not in chain:
        chain.append(error)
        error = error.__cause__ or error.__context__
    return chain


@pytest.mark.parametrize(
    "put",
    [
        _echoing,
        lambda request: httpx.Response(200, json=SYSTEM_LINUX),
        _echoing_error,
        lambda request: error_answer(500, "internal"),
        lambda request: error_answer(401, "unauthorized"),
        _time_out,
        _disconnect,
    ],
    ids=["echo", "plain", "422-echo", "500", "401", "timeout", "disconnect"],
)
async def test_the_password_is_nowhere_but_in_the_body(
    connect: Connect, caplog: pytest.LogCaptureFixture, put: Handler
) -> None:
    handler = _Clock(put=put)
    clock = connect(handler)
    _levels(caplog)
    caught: BaseException | None = None

    try:
        await _configure(clock, "net-a", _PASSWORD, hostname="kitchen")
    except AwtrixError as raised:
        caught = raised

    if put not in (_time_out, _disconnect):
        assert caplog.records
    assert _PASSWORD not in caplog.text
    assert not any(_PASSWORD in record.getMessage() for record in caplog.records)
    assert not any(_PASSWORD in str(record.args) for record in caplog.records)
    # An ApiError carries the message of the clock as it was sent, so a clock that
    # echoes the body in its message repeats the password there, as documented.
    for error in _chain(caught) if put is not _echoing_error else []:
        assert _PASSWORD not in str(error)
        assert _PASSWORD not in repr(error)
        assert _PASSWORD not in repr(error.args)
    assert _PASSWORD in _body(handler.requests[0])


async def test_the_password_is_not_in_the_log_of_a_restart_that_fails(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(reboot=lambda request: error_answer(500, "internal")))
    _levels(caplog)

    with pytest.raises(ApiError) as caught:
        await _configure(clock, "net-a", _PASSWORD)

    assert _PASSWORD not in caplog.text
    for error in _chain(caught.value):
        assert _PASSWORD not in repr(error)


def test_the_password_is_not_in_the_text_of_the_helper() -> None:
    update = wifi_setup_update("net-a", _PASSWORD, "kitchen")

    assert _PASSWORD not in repr(update)
    assert _PASSWORD not in str(update)
    assert _PASSWORD not in update.model_dump_json()


# Cancellation of the asynchronous client.


async def test_a_call_that_is_cancelled_during_the_put_is_cancelled() -> None:
    entered = asyncio.Event()
    never = asyncio.Event()
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if len(paths) == 1:
            entered.set()
            await never.wait()
        if request.url.path == _SYSTEM:
            return httpx.Response(200, json=SYSTEM_LINUX)
        return ok_answer()

    clock = AsyncDriver(cast("Handler", handler), "clock.invalid")
    try:
        task = asyncio.create_task(
            clock.client.system.configure_wifi("net-a", _PASSWORD)
        )
        await entered.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
        # The exchange that was on its way ends first, as the client holds its lock.
        never.set()
        # The client can be used again, and a new call sends both requests.
        await clock.client.system.configure_wifi("net-a", _PASSWORD)
    finally:
        await clock.close()

    assert paths == [_SYSTEM, _SYSTEM, _REBOOT]


async def test_a_call_that_is_cancelled_during_the_restart_is_cancelled() -> None:
    entered = asyncio.Event()
    never = asyncio.Event()
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _REBOOT and paths.count(_REBOOT) == 1:
            entered.set()
            await never.wait()
        if request.url.path == _SYSTEM:
            return httpx.Response(200, json=SYSTEM_LINUX)
        return ok_answer()

    clock = AsyncDriver(cast("Handler", handler), "clock.invalid")
    try:
        task = asyncio.create_task(
            clock.client.system.configure_wifi("net-a", _PASSWORD)
        )
        await entered.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
        never.set()
        await clock.client.system.configure_wifi("net-a", _PASSWORD, reboot=False)
    finally:
        await clock.close()

    # The put went out once before the cancellation, and nothing cleans up.
    assert paths == [_SYSTEM, _REBOOT, _SYSTEM]
