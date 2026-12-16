"""Tests for ``mqtt_tls.set_ca`` of both clients."""

import inspect
import json
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncMqttTlsResource,
    AuthenticationError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    MqttTlsResource,
    MqttTlsState,
    NotFoundError,
    NotPersistedError,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve
from tests.pems import CA, OTHER_CA

_CA_PATH = "/api/v1/mqtt/tls/ca"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-8842-vt"
_MQTT_TLS = {**LINUX_CAPABILITIES, "mqttTls": True}
_NO_MQTT_TLS = {**LINUX_CAPABILITIES, "mqttTls": False}
_UPLOADED: dict[str, Any] = {"ca": "uploaded", "pending": None}
_LIMIT = 6 * 65536 + 64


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
        return httpx.Response(200, json=_UPLOADED)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _set(clock: Driver, pem: Any = CA) -> MqttTlsState:
    return await resolve(clock.client.mqtt_tls.set_ca(pem))


def test_set_ca_takes_a_text_and_returns_the_state() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        signature = inspect.signature(cls.set_ca, eval_str=True)

        assert list(signature.parameters) == ["self", "pem"]
        assert signature.parameters["pem"].annotation is str
        assert signature.return_annotation is MqttTlsState


def test_set_ca_is_a_coroutine_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(MqttTlsResource.set_ca)
    assert inspect.iscoroutinefunction(AsyncMqttTlsResource.set_ca)


def test_the_docstrings_say_what_a_wrong_authority_does() -> None:
    for cls in (MqttTlsResource, AsyncMqttTlsResource):
        doc = " ".join((cls.set_ca.__doc__ or "").split())
        assert "Seen on awtrix-linux" in doc
        assert "upstream description" in doc
        assert "EXPERIMENTAL" in doc
        assert "never returns what was uploaded" in doc
        assert "the access by HTTP does not" in doc
        assert "stops the MQTT connection" in doc
        assert "TC002" in doc


async def test_an_upload_sends_one_put_with_exactly_the_certificate(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    state = await _set(clock)

    assert (state.ca, state.pending) == ("uploaded", None)
    (request,) = handler.sent
    assert request.method == "PUT"
    assert request.url.path == _CA_PATH
    assert request.url.query == b""
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {"certificate": CA}
    assert (
        request.content
        == json.dumps(
            {"certificate": CA}, separators=(",", ":"), ensure_ascii=False
        ).encode()
    )


@pytest.mark.parametrize(
    "pem",
    [
        CA + OTHER_CA,
        CA.replace("\n", "\r\n"),
        "# a comment\n" + CA,
        CA + "\ntrailing text\n",
        CA.rstrip("\n"),
        "\n\n" + CA,
        CA.replace("CERTIFICATE", "X509 CERTIFICATE"),
    ],
    ids=["bundle", "crlf", "text-before", "text-after", "no-newline", "blank", "x509"],
)
async def test_the_text_reaches_the_clock_unchanged(connect: Connect, pem: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, pem)

    (request,) = handler.sent
    assert json.loads(request.content) == {"certificate": pem}


async def test_the_capabilities_are_read_once_and_then_each_upload_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock)
    await _set(clock, OTHER_CA)

    assert handler.paths == [_CAPABILITIES, _CA_PATH, _CA_PATH]


async def test_a_clock_without_the_flag_is_refused_before_the_request(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_MQTT_TLS)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _set(clock)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "uploading the broker CA"
    assert caught.value.platform == "linux"


async def test_the_flag_decides_and_no_platform_is_named(connect: Connect) -> None:
    handler = _Clock(capabilities={**TC002_CAPABILITIES, "mqttTls": True})
    clock = connect(handler)

    await _set(clock)

    assert handler.paths == [_CAPABILITIES, _CA_PATH]


async def test_a_text_that_is_refused_sends_nothing_at_all(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    for bad in (None, 5, "", f"# {_MARK}", CA + "PRIVATE KEY"):
        with pytest.raises(ValueError, match="pem"):
            await _set(clock, bad)

    assert handler.requests == []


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
        await _set(clock)


async def test_a_404_with_the_flag_still_set_is_a_not_found_error(
    connect: Connect,
) -> None:
    clock = connect(_Clock(error_answer(404, "notFound")))

    with pytest.raises(NotFoundError):
        await _set(clock)


async def test_a_422_is_an_invalid_value_with_the_field_certificate(
    connect: Connect,
) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "invalid certificate",
            "field": "certificate",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(InvalidValueError) as caught:
        await _set(clock, CA.replace("MII", "MIJ", 1))

    assert caught.value.field == "certificate"
    assert caught.value.status == 422
    assert len(clock.sleeps) == 0


async def test_a_507_is_an_insufficient_storage_and_no_not_persisted_error(
    connect: Connect,
) -> None:
    body = {"error": {"code": "insufficientStorage", "message": "not saved"}}
    handler = _Clock(httpx.Response(507, json=body))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _set(clock)

    assert not isinstance(caught.value, NotPersistedError)
    assert len(handler.sent) == 1


async def test_a_wrong_login_is_an_authentication_error(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(401, "unauthorized")))

    with pytest.raises(AuthenticationError):
        await _set(clock)


async def test_a_busy_clock_is_asked_again_with_the_same_body(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=_MQTT_TLS)
        requests.append(request)
        return answers.pop(0) if answers else httpx.Response(200, json=_UPLOADED)

    clock = connect(handler)

    assert (await _set(clock)).ca == "uploaded"
    assert len(clock.sleeps) == 1
    assert [r.content for r in requests] == [requests[0].content] * 2
    assert json.loads(requests[1].content) == {"certificate": CA}


async def test_an_unavailable_clock_is_not_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "unavailable"))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _set(clock)

    assert len(handler.sent) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "invalidJson", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (500, "internal", ApiError),
    ],
)
async def test_the_other_errors_of_the_clock_are_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _set(clock)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json={"ca": "uploaded"}),
        lambda: httpx.Response(200, json={"ok": True}),
    ],
    ids=["text", "empty", "missing", "ok"],
)
async def test_an_answer_that_is_no_state_is_an_invalid_response(
    connect: Connect, answer: Any
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError):
        await _set(clock)


async def test_a_text_of_the_longest_size_made_of_control_characters_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    block = "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----\n"
    pem = block + "\x01" * (65536 - len(block))

    await _set(clock, pem)

    (request,) = handler.sent
    assert 6 * 65000 < len(request.content) <= _LIMIT
    assert handler.paths == [_CAPABILITIES, _CA_PATH]


async def test_a_text_of_65536_bytes_is_sent_and_one_of_65537_is_not(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, CA + "\n" * (65536 - len(CA)))
    with pytest.raises(ValueError, match="at most 65536 bytes"):
        await _set(clock, CA + "\n" * (65537 - len(CA)))

    assert len(handler.sent) == 1
