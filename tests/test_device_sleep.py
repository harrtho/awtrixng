"""Tests for putting the clock to sleep with ``device.sleep``."""

import inspect
import json
import math
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    RequestTimeout,
    UnsupportedFeatureError,
)
from awtrixng._requests.base import parse_ok
from awtrixng._requests.device import sleep_device
from awtrixng._resources.device import AsyncDeviceResource, DeviceResource
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Handler, error_answer, ok_answer, resolve

_PATH = "/api/v1/device/sleep"
_CAPABILITIES = "/api/v1/capabilities"
_LOGIN = {"username": "admin", "password": "pass-word"}
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**ESP32_CAPABILITIES, "platform": {"id": "esp64"}}
_LONGEST = 2**31 - 1


class _Clock:
    """A clock that answers the capabilities and the sleep in turn.

    The last answer of each is given to all further requests. The paths of all
    requests are in ``paths``, and the requests for the sleep in ``sleeps``.
    """

    def __init__(
        self,
        *answers: httpx.Response,
        capabilities: tuple[dict[str, Any] | httpx.Response, ...] = (
            ESP32_CAPABILITIES,
        ),
    ) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.capabilities = list(capabilities)
        self.paths: list[str] = []
        self.sleeps: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            given = (
                self.capabilities.pop(0)
                if len(self.capabilities) > 1
                else self.capabilities[0]
            )
            if isinstance(given, httpx.Response):
                return given
            return httpx.Response(200, json=given)
        assert request.url.path == _PATH
        self.sleeps.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _sleep(clock: Any, duration: object = 1000) -> None:
    sleep: Any = clock.client.device.sleep
    await resolve(sleep(duration))


# The request.


@pytest.mark.parametrize(
    "platform", [ESP32_CAPABILITIES, _ESP32S3], ids=["esp32", "esp32s3"]
)
async def test_the_clock_is_put_to_sleep_with_a_post(
    connect: Connect, platform: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=(platform,))
    clock = connect(handler, **_LOGIN)

    await _sleep(clock, 1000)

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sleeps
    assert request.method == "POST"
    assert request.url.raw_path == _PATH.encode()
    assert request.url.query == b""
    assert json.loads(request.read()) == {"durationMs": 1000}
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


@pytest.mark.parametrize(
    ("duration", "milliseconds"),
    [
        (1, 1),
        (1000, 1000),
        (_LONGEST, _LONGEST),
        (timedelta(milliseconds=1), 1),
        (timedelta(seconds=90), 90_000),
        (timedelta(days=1), 86_400_000),
        (timedelta(milliseconds=_LONGEST), _LONGEST),
    ],
)
async def test_the_body_holds_whole_milliseconds_only(
    connect: Connect, duration: int | timedelta, milliseconds: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _sleep(clock, duration)

    (request,) = handler.sleeps
    body = json.loads(request.read())
    assert body == {"durationMs": milliseconds}
    assert type(body["durationMs"]) is int


async def test_nothing_is_returned(connect: Connect) -> None:
    clock = connect(_Clock())

    sleep: Any = clock.client.device.sleep

    assert await resolve(sleep(1000)) is None


def test_the_signature_takes_the_duration() -> None:
    sync = inspect.signature(DeviceResource.sleep, eval_str=True)

    assert list(sync.parameters) == ["self", "duration"]
    assert sync == inspect.signature(AsyncDeviceResource.sleep, eval_str=True)


def test_the_docstring_of_the_async_client_adds_only_the_cancelled_call() -> None:
    sync = inspect.getdoc(DeviceResource.sleep)
    asynchronous = inspect.getdoc(AsyncDeviceResource.sleep)

    assert sync is not None
    assert asynchronous is not None
    assert asynchronous.startswith(sync)
    assert "cancelled" in asynchronous.removeprefix(sync)


def test_the_builder_makes_an_operation_that_needs_deep_sleep() -> None:
    operation = sleep_device(1500)

    assert (operation.method, operation.path) == ("POST", _PATH)
    assert operation.parse is parse_ok
    assert operation.query == {}
    assert operation.drops_capabilities is True
    assert operation.json_body == {"durationMs": 1500}
    assert operation.requires is not None
    assert operation.requires.feature == "deep sleep"
    assert operation.requires.platforms == {"esp32", "esp32s3"}
    assert operation.requires.flags == frozenset()


# The checks before anything is sent.

_BAD = [
    pytest.param(0, id="0"),
    pytest.param(-1, id="-1"),
    pytest.param(_LONGEST + 1, id="2**31"),
    pytest.param(2**63, id="2**63"),
    pytest.param(True, id="True"),
    pytest.param(False, id="False"),
    pytest.param(1000.0, id="1000.0"),
    pytest.param(1.5, id="1.5"),
    pytest.param(math.nan, id="nan"),
    pytest.param(math.inf, id="inf"),
    pytest.param("1000", id="text"),
    pytest.param(b"1000", id="bytes"),
    pytest.param(None, id="None"),
    pytest.param([1000], id="list"),
    pytest.param({"durationMs": 1000}, id="dict"),
    pytest.param(timedelta(0), id="timedelta 0"),
    pytest.param(timedelta(milliseconds=-5), id="timedelta negative"),
    pytest.param(timedelta(microseconds=1500), id="timedelta not whole"),
    pytest.param(timedelta(microseconds=500), id="timedelta below 1 ms"),
    pytest.param(timedelta(milliseconds=_LONGEST + 1), id="timedelta above"),
    pytest.param(timedelta(days=999_999_999), id="timedelta largest"),
]


@pytest.mark.parametrize("duration", _BAD)
async def test_a_bad_duration_sends_nothing(connect: Connect, duration: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="duration"):
        await _sleep(clock, duration)

    assert handler.paths == []


@pytest.mark.parametrize("duration", _BAD)
def test_the_builder_refuses_a_bad_duration(duration: object) -> None:
    with pytest.raises(ValueError, match="duration"):
        sleep_device(duration)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "duration",
    ["7654321", 2**40 + 7654321, 4.7654321, timedelta(microseconds=7654321)],
)
def test_the_message_names_the_argument_but_not_the_value(duration: object) -> None:
    with pytest.raises(ValueError, match="duration") as caught:
        sleep_device(duration)  # type: ignore[arg-type]

    assert "7654321" not in str(caught.value)


@pytest.mark.parametrize(
    ("duration", "words"),
    [
        (timedelta(microseconds=1500), "whole milliseconds"),
        (timedelta(microseconds=500), "whole milliseconds"),
        (1.5, "not a bool, float or text"),
        ("text", "not a bool, float or text"),
        (True, "not a bool, float or text"),
        (0, "from 1 to 2147483647 ms"),
        (_LONGEST + 1, "from 1 to 2147483647 ms"),
        (timedelta(0), "from 1 to 2147483647 ms"),
    ],
)
def test_the_message_fits_the_reason(duration: object, words: str) -> None:
    with pytest.raises(ValueError, match="duration") as caught:
        sleep_device(duration)  # type: ignore[arg-type]

    assert words in str(caught.value)
    if isinstance(duration, timedelta) and duration.microseconds % 1000:
        assert "float" not in str(caught.value)


async def test_a_bad_duration_leaves_the_cache_alone(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ValueError, match="duration"):
        await _sleep(clock, 0)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES]


async def test_the_duration_is_needed(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.device.sleep())  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        await resolve(clock.client.device.sleep(1000, 2))  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        await resolve(clock.client.device.sleep(durationMs=1000))  # type: ignore[call-arg]

    assert handler.paths == []


# The platform.


@pytest.mark.parametrize(
    ("answer", "platform"),
    [(TC002_CAPABILITIES, "tc002"), (LINUX_CAPABILITIES, "linux")],
)
async def test_a_tc002_and_a_linux_clock_are_refused_without_a_sleep(
    connect: Connect, answer: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=(answer,))
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _sleep(clock)

    assert handler.paths == [_CAPABILITIES]
    assert (caught.value.feature, caught.value.platform) == ("deep sleep", platform)
    assert str(caught.value) == f"deep sleep is not supported on platform {platform}"


async def test_an_unknown_platform_is_sent_to(connect: Connect) -> None:
    handler = _Clock(capabilities=(_NEWER,))
    clock = connect(handler)

    await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_capabilities_are_read_once_when_none_are_cached(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_met_capabilities_in_the_cache_cost_no_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_unmet_capabilities_in_the_cache_are_read_once_more(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=(TC002_CAPABILITIES, ESP32_CAPABILITIES))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, _PATH]


async def test_unmet_capabilities_that_are_still_unmet_send_no_sleep(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=(LINUX_CAPABILITIES,))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(UnsupportedFeatureError):
        await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES]


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=request)


def _disconnect(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("closed", request=request)


def _refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (lambda: error_answer(401, "unauthorized"), AuthenticationError),
        (lambda: error_answer(403, "forbidden"), ForbiddenError),
        (lambda: error_answer(503, "serviceBusy"), DeviceBusyError),
        (lambda: error_answer(500, "internal"), ApiError),
        (lambda: httpx.Response(200, content=b"?"), InvalidResponseError),
    ],
    ids=["401", "403", "503", "500", "not JSON"],
)
async def test_a_failing_read_of_the_capabilities_sends_no_sleep(
    connect: Connect, failure: Callable[[], httpx.Response], error: type[Exception]
) -> None:
    handler = _Clock(capabilities=(failure(),))
    clock = connect(handler, max_retries=1)

    with pytest.raises(error):
        await _sleep(clock)

    assert _PATH not in handler.paths
    assert handler.sleeps == []


@pytest.mark.parametrize(
    ("outcome", "error"),
    [(_time_out, RequestTimeout), (_refuse_connection, ConnectionFailed)],
)
async def test_a_lost_connection_while_reading_the_capabilities_sends_no_sleep(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return outcome(request)

    clock = connect(handler)

    with pytest.raises(error):
        await _sleep(clock)

    assert paths == [_CAPABILITIES]


# The answer.


@pytest.mark.parametrize("content", [b'{"ok":true}', b'{"ok":true,"extra":1}'])
async def test_the_answer_is_taken(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    await _sleep(clock)


@pytest.mark.parametrize(
    "content",
    [b'{"ok":false}', b"{}", b"[]", b"null", b'"ok"', b"", b"not json", b'{"ok":1}'],
)
async def test_an_answer_that_does_not_say_ok_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _sleep(clock)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (422, "validationFailed", InvalidValueError),
        (500, "internal", ApiError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _sleep(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.sleeps) == 1


async def test_the_field_of_a_422_is_kept(connect: Connect) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "must be an integer > 0",
            "field": "durationMs",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(ApiError) as caught:
        await _sleep(clock)

    assert (caught.value.status, caught.value.field) == (422, "durationMs")


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _sleep(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _sleep(clock)

    assert len(handler.sleeps) == 3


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
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=ESP32_CAPABILITIES)
        return outcome(request)

    clock = connect(handler)

    with pytest.raises(error):
        await _sleep(clock)

    assert paths == [_CAPABILITIES, _PATH]
    assert clock.sleeps == []


# The cache.


@pytest.mark.parametrize(
    "outcome",
    [
        ok_answer,
        lambda request: error_answer(422, "validationFailed"),
        lambda request: httpx.Response(200, content=b"?"),
        lambda request: error_answer(401, "unauthorized"),
        lambda request: error_answer(503, "serviceBusy"),
        _disconnect,
        _time_out,
    ],
    ids=[
        "200",
        "422",
        "InvalidResponseError",
        "401",
        "503",
        "ConnectionFailed",
        "RequestTimeout",
    ],
)
async def test_the_capabilities_are_dropped_after_the_request_was_sent(
    connect: Connect, outcome: Handler
) -> None:
    paths: list[str] = []
    answers = [ESP32_CAPABILITIES, TC002_CAPABILITIES]

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _PATH:
            return outcome(request)
        return httpx.Response(200, json=answers.pop(0))

    clock = connect(handler)

    try:
        await _sleep(clock)
    except (ApiError, InvalidResponseError, ConnectionFailed, RequestTimeout):
        pass
    after = await resolve(clock.client.device.capabilities())

    assert after.platform.id == "tc002"
    assert paths[0] == paths[-1] == _CAPABILITIES
    assert set(paths[1:-1]) == {_PATH}


async def test_each_call_sends_one_sleep(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _sleep(clock)
    await _sleep(clock)

    # The capabilities were dropped by the first, so the second reads them again.
    assert handler.paths == [_CAPABILITIES, _PATH, _CAPABILITIES, _PATH]
