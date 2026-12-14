"""Tests for restarting the clock with ``device.reboot``."""

import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ConnectionFailed,
    DeviceBusyError,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._requests.base import parse_ok
from awtrixng._requests.device import reboot_device
from awtrixng._resources.device import AsyncDeviceResource, DeviceResource
from awtrixng.models.base import UNSET
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Handler, error_answer, ok_answer, resolve

_PATH = "/api/v1/device/reboot"
_CAPABILITIES = "/api/v1/capabilities"
_LOGIN = {"username": "admin", "password": "pass-word"}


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


async def test_the_clock_is_restarted_with_a_post(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await resolve(clock.client.device.reboot())

    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == _PATH.encode()
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"].startswith("Basic ")


async def test_nothing_is_returned(connect: Connect) -> None:
    clock = connect(_Clock())

    reboot: Any = clock.client.device.reboot

    assert await resolve(reboot()) is None


async def test_no_argument_is_taken(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.device.reboot(True))  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        await resolve(clock.client.device.reboot(confirm=True))  # type: ignore[call-arg]

    assert handler.requests == []


def test_the_signature_has_no_argument() -> None:
    assert list(inspect.signature(DeviceResource.reboot).parameters) == ["self"]
    assert list(inspect.signature(AsyncDeviceResource.reboot).parameters) == ["self"]


def test_both_clients_have_the_same_signature() -> None:
    assert inspect.signature(DeviceResource.reboot, eval_str=True) == (
        inspect.signature(AsyncDeviceResource.reboot, eval_str=True)
    )


def test_the_docstring_of_the_async_client_adds_only_the_cancelled_call() -> None:
    sync = inspect.getdoc(DeviceResource.reboot)
    asynchronous = inspect.getdoc(AsyncDeviceResource.reboot)

    assert sync is not None
    assert asynchronous is not None
    assert asynchronous.startswith(sync)
    assert "cancelled" in asynchronous.removeprefix(sync)


def test_the_builder_makes_a_plain_operation() -> None:
    operation = reboot_device()

    assert (operation.method, operation.path) == ("POST", _PATH)
    assert operation.parse is parse_ok
    assert operation.query == {}
    assert operation.requires is None
    assert operation.drops_capabilities is True
    assert operation.content is None
    assert operation.files == ()
    assert operation.json_body is UNSET


@pytest.mark.parametrize("content", [b'{"ok":true}', b'{"ok":true,"extra":1}'])
async def test_the_answer_is_taken(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    await resolve(clock.client.device.reboot())


@pytest.mark.parametrize(
    "content",
    [
        b'{"ok":false}',
        b"{}",
        b"[]",
        b"null",
        b'"ok"',
        b"",
        b"not json",
        b'{"ok":"true"}',
        b'{"ok":1}',
    ],
)
async def test_an_answer_that_does_not_say_ok_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.device.reboot())


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await resolve(clock.client.device.reboot())

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await resolve(clock.client.device.reboot())

    assert [request.url.path for request in handler.requests] == [_PATH, _PATH]
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await resolve(clock.client.device.reboot())

    assert len(handler.requests) == 3


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=request)


def _disconnect(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("closed", request=request)


def _refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (_time_out, RequestTimeout),
        (_disconnect, ConnectionFailed),
        (_refuse_connection, ConnectionFailed),
    ],
)
async def test_a_lost_connection_raises_and_is_not_retried(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return outcome(request)

    clock = connect(handler)

    with pytest.raises(error):
        await resolve(clock.client.device.reboot())

    assert paths == [_PATH]
    assert clock.sleeps == []


class _Restarting:
    """A clock that is an ESP32 until it has been restarted, and then a TC002.

    ``outcome`` gives its answer to the restart.
    """

    def __init__(self, outcome: Handler = ok_answer) -> None:
        self.outcome = outcome
        self.capabilities = ESP32_CAPABILITIES
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _PATH:
            self.capabilities = TC002_CAPABILITIES
            return self.outcome(request)
        return httpx.Response(200, json=self.capabilities)


@pytest.mark.parametrize(
    "outcome",
    [
        ok_answer,
        lambda request: error_answer(500, "internal"),
        lambda request: httpx.Response(200, content=b"?"),
        lambda request: error_answer(401, "unauthorized"),
        lambda request: error_answer(503, "serviceBusy"),
        _disconnect,
        _time_out,
    ],
    ids=[
        "200",
        "500",
        "InvalidResponseError",
        "401",
        "503 after retries",
        "ConnectionFailed",
        "RequestTimeout",
    ],
)
async def test_the_capabilities_are_dropped_after_the_request_was_sent(
    connect: Connect, outcome: Handler
) -> None:
    handler = _Restarting(outcome)
    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())

    try:
        await resolve(clock.client.device.reboot())
    except (ApiError, InvalidResponseError, ConnectionFailed, RequestTimeout):
        pass
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()
    # A busy clock is asked again, so there can be more than one restart.
    assert handler.paths[0] == handler.paths[-1] == _CAPABILITIES
    assert set(handler.paths[1:-1]) == {_PATH}


async def test_no_request_for_the_capabilities_is_sent_first(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.device.reboot())

    assert [request.url.path for request in handler.requests] == [_PATH]


async def test_each_call_sends_one_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.device.reboot())
    await resolve(clock.client.device.reboot())

    assert len(handler.requests) == 2
