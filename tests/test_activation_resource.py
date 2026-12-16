"""Tests for the methods of ``activation`` of both clients."""

import inspect
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    Activation,
    ActivationResource,
    ApiError,
    AsyncActivationResource,
    AuthenticationError,
    DeviceBusyError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/activation"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-5521-ar"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}


class _Clock:
    """A handler that answers the capabilities and one answer for everything else."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = TC002_CAPABILITIES,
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
        return httpx.Response(200, json={"consent": None})

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _get(clock: Driver) -> Activation:
    return await resolve(clock.client.activation.get())


async def _set(clock: Driver, consent: Any = False) -> Activation:
    return await resolve(clock.client.activation.set(consent))


@pytest.mark.parametrize("name", ["ActivationResource", "AsyncActivationResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_get_is_documented_and_takes_no_argument() -> None:
    for cls in (ActivationResource, AsyncActivationResource):
        signature = inspect.signature(cls.get, eval_str=True)

        assert list(signature.parameters) == ["self"]
        assert signature.return_annotation is Activation


def test_get_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(ActivationResource.get)
    assert inspect.iscoroutinefunction(AsyncActivationResource.get)


def test_the_docstrings_separate_what_was_seen_from_the_upstream_description() -> None:
    for cls in (ActivationResource, AsyncActivationResource):
        doc = cls.get.__doc__
        assert doc is not None
        assert "EXPERIMENTAL" in doc
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = (
        ActivationResource if isinstance(clock, SyncDriver) else AsyncActivationResource
    )
    assert type(clock.client.activation) is expected


async def test_a_read_sends_one_get_without_a_query_a_body_or_a_header(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    activation = await _get(clock)

    assert isinstance(activation, Activation)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert "content-type" not in request.headers
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


@pytest.mark.parametrize("consent", [True, False, None])
async def test_the_answer_is_read_as_it_is(
    connect: Connect, consent: bool | None
) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"consent": consent})))

    activation = await _get(clock)

    assert activation.consent is consent


async def test_an_unanswered_question_is_none_and_not_false(connect: Connect) -> None:
    clock = connect(_Clock())

    activation = await _get(clock)

    assert activation.consent is None


async def test_the_capabilities_are_read_once_and_then_the_answer(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _get(clock)
    await _get(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [
        (LINUX_CAPABILITIES, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
        ({**TC002_CAPABILITIES, "activation": False}, "tc002"),
    ],
)
async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _get(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the activation answer"
    assert caught.value.platform == platform


async def test_the_flag_decides_and_the_platform_does_not(connect: Connect) -> None:
    capabilities = {**LINUX_CAPABILITIES, "activation": True}
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _get(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_a_404_with_the_flag_is_a_not_found_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _get(clock)


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return (
            answers.pop(0) if answers else httpx.Response(200, json={"consent": True})
        )

    clock = connect(handler)

    assert (await _get(clock)).consent is True
    assert len(clock.sleeps) == 1


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _get(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _get(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json={}),
        lambda: httpx.Response(200, json={"consent": 1}),
        lambda: httpx.Response(200, json={"consent": [_MARK]}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "missing", "int", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _get(clock)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


# The answer to the question. Only False is ever sent to a clock in a test of this
# folder that reaches a transport, and none of them reaches a real clock.


def test_set_takes_the_consent_and_returns_the_activation() -> None:
    for cls in (ActivationResource, AsyncActivationResource):
        signature = inspect.signature(cls.set, eval_str=True)

        assert list(signature.parameters) == ["self", "consent"]
        assert signature.parameters["consent"].annotation is bool
        assert signature.return_annotation is Activation


def test_set_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(ActivationResource.set)
    assert inspect.iscoroutinefunction(AsyncActivationResource.set)


def test_the_docstrings_of_set_warn_that_true_cannot_be_taken_back() -> None:
    for cls in (ActivationResource, AsyncActivationResource):
        assert cls.set.__doc__ is not None
        doc = " ".join(cls.set.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "WARNING" in doc
        assert "cannot be taken back" in doc
        assert "AWTRIX Hub" in doc
        assert "Nothing here asks" in doc
        assert "upstream description" in doc
        assert "TC002" in doc


@pytest.mark.parametrize("consent", [True, False])
async def test_an_answer_sends_one_put_with_exactly_the_consent(
    connect: Connect, consent: bool
) -> None:
    handler = _Clock(httpx.Response(200, json={"consent": consent}))
    clock = connect(handler)

    activation = await _set(clock, consent)

    assert activation.consent is consent
    (request,) = handler.sent
    assert request.method == "PUT"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {"consent": consent}
    assert (
        request.content
        == json.dumps({"consent": consent}, separators=(",", ":")).encode()
    )
    assert "origin" not in request.headers
    assert not any(name.startswith("x-awtrix-") for name in request.headers)


@pytest.mark.parametrize(
    "consent", [1, 0, 1.0, "true", "false", "", None, [True], {"consent": True}]
)
async def test_a_value_that_is_no_bool_sends_nothing_at_all(
    connect: Connect, consent: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="consent must be True or False"):
        await _set(clock, consent)

    assert handler.requests == []


async def test_the_message_of_a_refusal_never_shows_the_value(
    connect: Connect,
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError) as caught:
        await _set(clock, _MARK)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_the_capabilities_are_read_once_and_each_answer_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json={"consent": False}))
    clock = connect(handler)

    await _set(clock, False)
    await _set(clock, False)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize(
    ("capabilities", "platform"),
    [
        (LINUX_CAPABILITIES, "linux"),
        (ESP32_CAPABILITIES, "esp32"),
        (_ESP32S3, "esp32s3"),
        ({**TC002_CAPABILITIES, "activation": False}, "tc002"),
    ],
)
async def test_a_clock_without_the_flag_is_refused_and_nothing_is_sent(
    connect: Connect, capabilities: dict[str, Any], platform: str
) -> None:
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _set(clock, False)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the activation answer"
    assert caught.value.platform == platform


async def test_a_422_is_an_invalid_value_with_the_field_consent(
    connect: Connect,
) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "expected true or false",
            "field": "consent",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(InvalidValueError) as caught:
        await _set(clock, False)

    assert caught.value.field == "consent"
    assert clock.sleeps == []


async def test_a_507_is_an_insufficient_storage_and_no_not_persisted_error(
    connect: Connect,
) -> None:
    body = {"error": {"code": "insufficientStorage", "message": "not saved"}}
    handler = _Clock(httpx.Response(507, json=body))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _set(clock, False)

    assert not isinstance(caught.value, NotPersistedError)
    assert len(handler.sent) == 1


async def test_a_404_to_an_answer_is_a_not_found_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _set(clock, False)


async def test_a_busy_clock_is_asked_again_with_the_same_body(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        requests.append(request)
        if answers:
            return answers.pop(0)
        return httpx.Response(200, json={"consent": False})

    clock = connect(handler)

    assert (await _set(clock, False)).consent is False
    assert len(clock.sleeps) == 1
    assert [r.content for r in requests] == [requests[0].content] * 2
    assert json.loads(requests[1].content) == {"consent": False}


async def test_a_clock_that_stays_busy_raises_the_busy_error_after_the_retries(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler)

    with pytest.raises(DeviceBusyError):
        await _set(clock, False)

    assert len(handler.sent) > 1
    assert {r.content for r in handler.sent} == {b'{"consent":false}'}


async def test_an_unavailable_clock_is_not_asked_again_for_an_answer(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _set(clock, False)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "invalidJson", ApiError),
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_other_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _set(clock, False)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, json={}),
        lambda: httpx.Response(200, json={"consent": 1}),
        lambda: httpx.Response(200, json={"consent": [_MARK]}),
    ],
    ids=["text", "missing", "int", "wrong-type"],
)
async def test_an_answer_to_the_question_that_cannot_be_read_shows_no_value(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _set(clock, False)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
