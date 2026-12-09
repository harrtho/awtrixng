"""Tests for resetting the settings of the clock."""

import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    ConfirmationRequiredError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._requests.base import parse_ok, require_confirmation
from awtrixng._requests.settings import reset_settings
from awtrixng._resources.settings import AsyncSettingsResource, SettingsResource
from awtrixng.models.base import UNSET
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, Handler, error_answer, ok_answer, resolve
from tests.hardware.transport import (
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)
from tests.routes import ROUTES

_PATH = "/api/v1/settings/reset"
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


async def _reset(clock: Driver, **options: Any) -> None:
    await resolve(clock.client.settings.reset(**options))


async def test_the_settings_are_reset_with_a_post(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await _reset(clock, confirm=True)

    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == _PATH.encode()
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"].startswith("Basic ")


async def test_nothing_is_returned(connect: Connect) -> None:
    clock = connect(_Clock())

    reset: Any = clock.client.settings.reset

    assert await resolve(reset(confirm=True)) is None


@pytest.mark.parametrize("options", [{}, {"confirm": False}], ids=["left out", "False"])
async def test_a_reset_without_confirmation_sends_nothing(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ConfirmationRequiredError):
        await _reset(clock, **options)

    assert handler.requests == []


@pytest.mark.parametrize("confirm", [None, 1, "yes", "True", [True], 1.0, object()])
async def test_only_true_confirms(connect: Connect, confirm: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ConfirmationRequiredError):
        await _reset(clock, confirm=confirm)

    assert handler.requests == []


async def test_the_refusal_names_the_action_and_the_way_out(
    connect: Connect,
) -> None:
    clock = connect(_Clock(), host="secret-clock.invalid", **_LOGIN)

    with pytest.raises(ConfirmationRequiredError) as caught:
        await _reset(clock)

    message = str(caught.value)
    assert "Resetting the settings" in message
    assert "confirm=True" in message
    assert "secret-clock" not in message
    assert "pass-word" not in message


async def test_confirm_can_only_be_given_by_keyword(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.settings.reset(True))  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        await resolve(clock.client.settings.reset(confirm=True, other=1))  # type: ignore[call-arg]

    assert handler.requests == []


@pytest.mark.parametrize("cls", [SettingsResource, AsyncSettingsResource])
def test_the_signature_has_a_keyword_only_confirm_that_defaults_to_false(
    cls: type[SettingsResource] | type[AsyncSettingsResource],
) -> None:
    parameters = inspect.signature(cls.reset).parameters

    assert list(parameters) == ["self", "confirm"]
    assert parameters["confirm"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["confirm"].default is False


def test_both_clients_have_the_same_signature() -> None:
    assert inspect.signature(SettingsResource.reset, eval_str=True) == (
        inspect.signature(AsyncSettingsResource.reset, eval_str=True)
    )


def test_the_builder_makes_a_plain_operation() -> None:
    operation = reset_settings(confirm=True)

    assert (operation.method, operation.path) == ("POST", _PATH)
    assert operation.parse is parse_ok
    assert operation.query == {}
    assert operation.requires is None
    assert operation.drops_capabilities is True
    assert operation.content is None
    assert operation.files == ()
    assert operation.json_body is UNSET


@pytest.mark.parametrize("confirm", [False, None, 1, "yes"])
def test_the_builder_refuses_without_confirmation(confirm: object) -> None:
    with pytest.raises(ConfirmationRequiredError):
        reset_settings(confirm=confirm)  # type: ignore[arg-type]


def test_the_helper_names_the_action_it_is_given() -> None:
    require_confirmation(True, "Anything")

    with pytest.raises(ConfirmationRequiredError, match="Anything needs confirm=True"):
        require_confirmation(False, "Anything")


@pytest.mark.parametrize("content", [b'{"ok":true}', b'{"ok":true,"extra":1}'])
async def test_the_answer_is_taken(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    await _reset(clock, confirm=True)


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
        await _reset(clock, confirm=True)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _reset(clock, confirm=True)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _reset(clock, confirm=True)

    assert [request.url.path for request in handler.requests] == [_PATH, _PATH]
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _reset(clock, confirm=True)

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
    connect: Connect,
    outcome: Handler,
    error: type[Exception],
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return outcome(request)

    clock = connect(handler)

    with pytest.raises(error):
        await _reset(clock, confirm=True)

    assert paths == [_PATH]
    assert clock.sleeps == []


class _Restarting:
    """A clock that is an ESP32 until it has been reset, and then a TC002.

    ``outcome`` gives its answer to the reset.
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
        await _reset(clock, confirm=True)
    except (ApiError, InvalidResponseError, ConnectionFailed, RequestTimeout):
        pass
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()
    # A busy clock is asked again, so there can be more than one reset.
    assert handler.paths[0] == handler.paths[-1] == _CAPABILITIES
    assert set(handler.paths[1:-1]) == {_PATH}


@pytest.mark.parametrize("options", [{}, {"confirm": False}, {"confirm": 1}])
async def test_the_capabilities_are_kept_when_nothing_was_sent(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Restarting()
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ConfirmationRequiredError):
        await _reset(clock, **options)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES]


async def test_no_request_for_the_capabilities_is_sent_first(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _reset(clock, confirm=True)

    assert [request.url.path for request in handler.requests] == [_PATH]


async def test_each_confirmed_call_sends_one_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _reset(clock, confirm=True)
    await _reset(clock, confirm=True)

    assert len(handler.requests) == 2


def test_the_route_is_listed_as_refused_for_the_hardware_tests() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F31"]

    assert (route.method, route.path) == ("POST", _PATH)
    assert "F31" in REFUSED_FEATURES
    assert "F31" not in REVERSIBLE_FEATURES


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")


@pytest.mark.parametrize("writes", [False, True])
def test_the_hardware_guard_refuses_the_reset_for_the_sync_client(
    writes: bool,
) -> None:
    transport = SafeTransport(_NeverCalled(), writes=writes)
    with (
        AwtrixClient("clock.invalid", transport=transport) as client,
        pytest.raises(RefusedRequestError),
    ):
        client.settings.reset(confirm=True)


@pytest.mark.parametrize("writes", [False, True])
async def test_the_hardware_guard_refuses_the_reset_for_the_async_client(
    writes: bool,
) -> None:
    transport = SafeAsyncTransport(_NeverCalled(), writes=writes)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        with pytest.raises(RefusedRequestError):
            await client.settings.reset(confirm=True)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "method", ["POST", "PUT", "PATCH", "GET", "HEAD", "DELETE", "OPTIONS"]
)
@pytest.mark.parametrize(
    "path",
    [
        _PATH,
        _PATH + "/",
        _PATH + "?confirm=true",
        "/API/V1/Settings/Reset",
        "/api/v1/settings/%72eset",
        "/api/v1//settings/./reset",
        "/api/v1/x/../settings/reset",
        "/api/v1/settings%2freset",
    ],
)
def test_the_hardware_guard_refuses_the_reset_path_with_every_option(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        check_request(
            httpx.Request(method, f"http://clock.invalid{path}"), writes=writes
        )
