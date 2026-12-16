"""Tests for the requests about the MQTT trust of the clock."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    InsufficientStorageError,
    InvalidResponseError,
    MqttTlsState,
    NotFoundError,
    NotPersistedError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.mqtt_tls import delete_mqtt_tls_ca, get_mqtt_tls
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-8842-vt"
_PATH = "/api/v1/mqtt/tls"
_FINGERPRINT = "ab" * 32


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_state_is_a_get_without_a_body_and_without_a_query() -> None:
    operation = get_mqtt_tls()

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_state_needs_the_flag_mqtt_tls_and_no_platform() -> None:
    requirement = get_mqtt_tls().requires

    assert requirement is not None
    assert requirement.feature == "the MQTT TLS state"
    assert requirement.flags == {"mqttTls"}
    assert requirement.platforms == frozenset()


def test_the_state_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        get_mqtt_tls(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("pending", [None, _FINGERPRINT])
def test_the_answer_is_a_mqtt_tls_state(pending: str | None) -> None:
    body = {"ca": "uploaded", "pending": pending}

    state = read_answer(get_mqtt_tls(), 200, {}, _answer(body))

    assert isinstance(state, MqttTlsState)
    assert state.ca == "uploaded"
    assert state.pending == pending


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"5",
        b"{}",
        b"not json",
        b'{"a": ',
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"ca": "public"}),
        _answer({"pending": None}),
    ],
)
def test_an_answer_that_is_no_state_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_mqtt_tls(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        {"ca": "public", "pending": [_MARK]},
        {"ca": "public", "pending": {"a": _MARK}},
        {"ca": [_MARK], "pending": None},
        {"ca": 5, "pending": f"{_MARK}-x"},
        f"{_MARK}-state",
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: object,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_mqtt_tls(), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
        (418, "teapot", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(get_mqtt_tls(), status, {}, _error(code))

    assert caught.value.status == status


_CA_PATH = "/api/v1/mqtt/tls/ca"


def test_the_deletion_is_a_delete_without_a_body_and_without_a_query() -> None:
    operation = delete_mqtt_tls_ca()

    assert operation.method == "DELETE"
    assert operation.path == _CA_PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "DELETE"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert "Content-Type" not in arguments["headers"]


def test_the_deletion_needs_the_flag_mqtt_tls_and_no_platform() -> None:
    requirement = delete_mqtt_tls_ca().requires

    assert requirement is not None
    assert requirement.feature == "deleting the broker CA"
    assert requirement.flags == {"mqttTls"}
    assert requirement.platforms == frozenset()


def test_the_deletion_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        delete_mqtt_tls_ca(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("ca", ["public", "unusable"])
def test_the_answer_of_a_deletion_is_a_mqtt_tls_state(ca: str) -> None:
    body = {"ca": ca, "pending": _FINGERPRINT}

    state = read_answer(delete_mqtt_tls_ca(), 200, {}, _answer(body))

    assert isinstance(state, MqttTlsState)
    assert (state.ca, state.pending) == (ca, _FINGERPRINT)


@pytest.mark.parametrize(
    "content",
    [b"", b"null", b"[]", b"{}", b"not json", b'{"ok": true}', _answer({"ca": "x"})],
)
def test_an_answer_to_a_deletion_that_is_no_state_is_an_invalid_response(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(delete_mqtt_tls_ca(), 200, {}, content)

    assert _CA_PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
        (500, "internal", ApiError),
    ],
)
def test_the_errors_of_a_deletion_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(delete_mqtt_tls_ca(), status, {}, _error(code))

    assert caught.value.status == status


def test_a_507_of_a_deletion_is_no_not_persisted_error() -> None:
    with pytest.raises(InsufficientStorageError) as caught:
        read_answer(
            delete_mqtt_tls_ca(), 507, {}, _error("insufficientStorage", "not saved")
        )

    assert not isinstance(caught.value, NotPersistedError)
