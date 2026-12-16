"""Tests for the methods of ``mqtt_tls`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncMqttTlsResource,
    AuthenticationError,
    InsufficientStorageError,
    InvalidResponseError,
    MqttTlsResource,
    MqttTlsState,
    NotFoundError,
    NotPersistedError,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_STATE_PATH = "/api/v1/mqtt/tls"
_CA_PATH = "/api/v1/mqtt/tls/ca"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-8842-vt"
_FINGERPRINT = "ab" * 32
# What awtrix-linux reported: the flag mqttTls.
_MQTT_TLS = {**LINUX_CAPABILITIES, "mqttTls": True}
_NO_MQTT_TLS = {**LINUX_CAPABILITIES, "mqttTls": False}
_PUBLIC: dict[str, Any] = {"ca": "public", "pending": None}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = _MQTT_TLS,
    ) -> None:
        self.answer = answer
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        if self.answer is not None:
            return self.answer
        return httpx.Response(200, json=_PUBLIC)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _state(clock: Driver) -> MqttTlsState:
    return await resolve(clock.client.mqtt_tls.state())


@pytest.mark.parametrize("name", ["MqttTlsResource", "AsyncMqttTlsResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_the_documented_methods() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"state", "set_ca", "delete_ca"}


def test_state_takes_no_argument_and_returns_the_state() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        signature = inspect.signature(cls.state, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is MqttTlsState


def test_state_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(MqttTlsResource.state)
    assert inspect.iscoroutinefunction(AsyncMqttTlsResource.state)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        doc = cls.state.__doc__
        assert doc is not None
        assert "Seen on awtrix-linux" in doc
        assert "upstream pages" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = (
        MqttTlsResource if isinstance(clock, SyncDriver) else AsyncMqttTlsResource
    )
    assert type(clock.client.mqtt_tls) is expected


async def test_a_read_sends_one_get_without_a_query_or_a_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    state = await _state(clock)

    assert isinstance(state, MqttTlsState)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _STATE_PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert (state.ca, state.pending) == ("public", None)


async def test_the_fingerprint_of_a_refused_broker_is_returned(
    connect: Connect,
) -> None:
    body = {"ca": "uploaded", "pending": _FINGERPRINT}
    clock = connect(_Clock(httpx.Response(200, json=body)))

    state = await _state(clock)

    assert (state.ca, state.pending) == ("uploaded", _FINGERPRINT)


async def test_the_capabilities_are_read_once_and_then_the_state(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _state(clock)
    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _STATE_PATH, _STATE_PATH]


async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_MQTT_TLS)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the MQTT TLS state"
    assert caught.value.platform == "linux"


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=LINUX_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_flag_decides_and_no_platform_is_named(connect: Connect) -> None:
    handler = _Clock(capabilities={**TC002_CAPABILITIES, "mqttTls": True})
    clock = connect(handler)

    await _state(clock)

    assert handler.paths == [_CAPABILITIES, _STATE_PATH]


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [_MQTT_TLS, _NO_MQTT_TLS]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _state(clock)


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _state(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_MQTT_TLS)
        return answers.pop(0) if answers else httpx.Response(200, json=_PUBLIC)

    clock = connect(handler)

    assert (await _state(clock)).ca == "public"
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _state(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _state(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={"ca": "public"}),
        lambda: httpx.Response(200, json={"ca": [_MARK], "pending": _MARK}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _state(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def _delete(clock: Driver) -> MqttTlsState:
    return await resolve(clock.client.mqtt_tls.delete_ca())


def test_delete_ca_takes_no_argument_and_returns_the_state() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        signature = inspect.signature(cls.delete_ca, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is MqttTlsState


def test_delete_ca_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(MqttTlsResource.delete_ca)
    assert inspect.iscoroutinefunction(AsyncMqttTlsResource.delete_ca)


def test_the_docstrings_of_the_deletion_say_what_it_changes_and_what_was_seen() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        doc = " ".join((cls.delete_ca.__doc__ or "").split())
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "never returns what was uploaded" in doc
        assert "the access by HTTP does not" in doc
        assert "unusable" in doc
        assert "TC002" in doc


async def test_a_deletion_sends_one_delete_without_a_query_or_a_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    state = await _delete(clock)

    assert (state.ca, state.pending) == ("public", None)
    (request,) = handler.sent
    assert request.method == "DELETE"
    assert request.url.path == _CA_PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers


async def test_a_second_deletion_is_sent_again_and_returns_the_state(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _delete(clock)
    state = await _delete(clock)

    assert handler.paths == [_CAPABILITIES, _CA_PATH, _CA_PATH]
    assert state.ca == "public"


async def test_a_clock_without_the_flag_is_refused_before_a_deletion(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_MQTT_TLS)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _delete(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "deleting the broker CA"
    assert caught.value.platform == "linux"


async def test_the_flag_decides_a_deletion_and_no_platform_is_named(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities={**TC002_CAPABILITIES, "mqttTls": True})
    clock = connect(handler)

    await _delete(clock)

    assert handler.paths == [_CAPABILITIES, _CA_PATH]


async def test_a_404_of_a_deletion_is_checked_against_the_flags_again(
    connect: Connect,
) -> None:
    capabilities = [_MQTT_TLS, _NO_MQTT_TLS]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    with pytest.raises(UnsupportedFeatureError):
        await _delete(connect(handler))
    with pytest.raises(NotFoundError):
        await _delete(connect(_Clock(error_answer(404, "notFound"))))


async def test_a_507_of_a_deletion_is_no_not_persisted_error(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(507, "insufficientStorage"))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _delete(clock)

    assert not isinstance(caught.value, NotPersistedError)
    assert len(handler.sent) == 1


async def test_a_busy_clock_is_asked_again_for_a_deletion(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_MQTT_TLS)
        methods.append(request.method)
        return answers.pop(0) if answers else httpx.Response(200, json=_PUBLIC)

    clock = connect(handler)

    assert (await _delete(clock)).ca == "public"
    assert methods == ["DELETE", "DELETE"]
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again_for_a_deletion(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _delete(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised_for_a_deletion(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _delete(clock)

    assert caught.value.status == status


async def test_an_answer_to_a_deletion_that_is_no_state_is_an_invalid_response(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": True})))

    with pytest.raises(InvalidResponseError):
        await _delete(clock)
