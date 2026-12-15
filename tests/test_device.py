"""Tests for the device methods of both clients and the version requests."""

import base64
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    DeviceState,
    ForbiddenError,
    InvalidResponseError,
)
from awtrixng._requests.device import get_plain_version, get_state
from tests.answers import ESP32_STATE, TC002_STATE
from tests.clients import Connect, error_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()


class _Clock:
    """A handler that always gives the same answer and keeps the requests."""

    def __init__(self, answer: httpx.Response) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer

    def assert_one_read_of(self, path: bytes) -> None:
        (request,) = self.requests
        assert request.method == "GET"
        # The raw path would also show a query.
        assert request.url.raw_path == path
        assert request.headers["Authorization"] == f"Basic {_BASIC}"
        assert "Content-Type" not in request.headers
        assert request.read() == b""


@pytest.mark.parametrize("name", ["DeviceResource", "AsyncDeviceResource"])
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize("answer", [ESP32_STATE, TC002_STATE])
async def test_state_is_read(connect: Connect, answer: dict[str, Any]) -> None:
    handler = _Clock(httpx.Response(200, json=answer))
    clock = connect(handler, **_LOGIN)

    state = await resolve(clock.client.device.state())

    assert state == DeviceState.model_validate(answer)
    handler.assert_one_read_of(b"/api/v1/device")


async def test_version_is_read(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, json={"version": "1.3.0", "added": 1}))
    clock = connect(handler, **_LOGIN)

    assert await resolve(clock.client.device.version()) == "1.3.0"
    handler.assert_one_read_of(b"/api/v1/version")


async def test_version_is_read_as_plain_text(connect: Connect) -> None:
    headers = {"Content-Type": "text/plain"}
    handler = _Clock(httpx.Response(200, content=b"1.3.0", headers=headers))
    clock = connect(handler, **_LOGIN)

    assert await clock.send(get_plain_version()) == "1.3.0"
    handler.assert_one_read_of(b"/version")


def test_plain_version_uses_the_timeout_of_the_client_by_default() -> None:
    assert get_plain_version().timeout is None


def test_plain_version_can_set_its_own_timeout() -> None:
    assert get_plain_version(timeout=2.5).timeout == 2.5


async def test_plain_version_is_sent_with_its_own_timeout(connect: Connect) -> None:
    timeouts: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"])
        return httpx.Response(200, content=b"1.3.0")

    clock = connect(handler, timeout=10.0)

    assert await clock.send(get_plain_version(timeout=2.5)) == "1.3.0"
    assert await clock.send(get_plain_version()) == "1.3.0"
    assert [extension["read"] for extension in timeouts] == [2.5, 10.0]


def test_state_uses_the_timeout_of_the_client_by_default() -> None:
    assert get_state().timeout is None


def test_state_can_set_its_own_timeout() -> None:
    assert get_state(2.5).timeout == 2.5


async def test_state_is_sent_with_its_own_timeout(connect: Connect) -> None:
    timeouts: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"])
        return httpx.Response(200, json=ESP32_STATE)

    clock = connect(handler, timeout=10.0)

    await clock.send(get_state(2.5))
    await clock.send(get_state())
    assert [extension["read"] for extension in timeouts] == [2.5, 10.0]


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        # The version cannot be read while the clock is being set up.
        (403, "forbidden", ForbiddenError),
        (405, "methodNotAllowed", ApiError),
    ],
)
@pytest.mark.parametrize("method", ["state", "version"])
async def test_error_answer_raises(
    connect: Connect, method: str, status: int, code: str, expected: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(expected) as caught:
        await resolve(getattr(clock.client.device, method)())

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"version":13}', b'"1.3.0"'],
)
@pytest.mark.parametrize("method", ["state", "version"])
async def test_invalid_answer_raises(
    connect: Connect, method: str, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await resolve(getattr(clock.client.device, method)())


async def test_plain_version_that_is_not_text_raises(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, content=b"\xff")))

    with pytest.raises(InvalidResponseError):
        await clock.send(get_plain_version())
