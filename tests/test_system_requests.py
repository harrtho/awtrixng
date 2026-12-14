"""Tests for the request that reads the configuration of the system."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    SystemConfig,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.system import get_system
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET
from tests.answers import SYSTEM_LINUX

_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}
_NOT_BOOLS: list[Any] = [None, 0, 1, "", "1", "yes", "True", [], {}, 1.0, b"1"]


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


def _answer(body: dict[str, Any]) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_request_is_a_get_without_a_body_and_without_a_query_by_default() -> None:
    operation = get_system()

    assert operation.method == "GET"
    assert operation.path == "/api/v1/system"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.requires is None
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_false_sends_no_query_at_all_and_never_secrets_zero() -> None:
    operation = get_system(include_secrets=False)

    assert dict(operation.query) == {}
    assert "secrets" not in repr(operation)
    assert request_arguments(_config(), operation)["params"] is None


def test_true_sends_exactly_secrets_equals_one() -> None:
    operation = get_system(include_secrets=True)

    assert operation.method == "GET"
    assert operation.path == "/api/v1/system"
    assert dict(operation.query) == {"secrets": "1"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert request_arguments(_config(), operation)["params"] == {"secrets": "1"}


def test_the_request_has_no_positional_arguments() -> None:
    with pytest.raises(TypeError):
        get_system(True)  # type: ignore[call-arg]


@pytest.mark.parametrize("value", _NOT_BOOLS)
def test_an_include_secrets_that_is_no_bool_is_refused_without_its_value(
    value: Any,
) -> None:
    with pytest.raises(ValueError, match="include_secrets must be a bool") as caught:
        get_system(include_secrets=value)

    assert type(caught.value) is ValueError
    assert str(caught.value) == (
        f"include_secrets must be a bool, not {type(value).__name__}"
    )


def test_the_refusal_of_a_secret_text_does_not_show_it() -> None:
    with pytest.raises(ValueError, match="include_secrets") as caught:
        get_system(include_secrets=_MARK)  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)


def test_the_answer_is_a_system_config() -> None:
    config = read_answer(get_system(), 200, {}, _answer(SYSTEM_LINUX))

    assert isinstance(config, SystemConfig)
    assert config.mqtt_port == 8883
    assert config.wifi_pass is None


def test_the_answer_with_the_secrets_holds_them_as_secrets() -> None:
    config = read_answer(
        get_system(include_secrets=True), 200, {}, _answer({**SYSTEM_LINUX, **_SECRETS})
    )

    assert config.wifi_pass is not None
    assert config.wifi_pass.get_secret_value() == _SECRETS["wifiPass"]
    assert _MARK not in repr(config)


def test_an_empty_object_is_a_config_that_sets_nothing() -> None:
    config = read_answer(get_system(), 200, {}, b"{}")

    assert config.model_fields_set == set()


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"5",
        b"not json",
        b'{"a": ',
        b"<html>" + _MARK.encode() + b"</html>",
    ],
)
def test_an_answer_that_is_no_json_object_is_an_invalid_response(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_system(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert "/api/v1/system" in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        {"mqttPort": f"{_MARK}-port"},
        {"mqttEnabled": f"{_MARK}-switch"},
        {"hostname": [_MARK]},
        {"wifiPass": {"x": _MARK}},
        {**_SECRETS, "tempOffset": f"{_MARK}-float"},
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: dict[str, Any],
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_system(include_secrets=True), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internal", ApiError),
        (418, "teapot", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    for include_secrets in (False, True):
        with pytest.raises(error) as caught:
            read_answer(
                get_system(include_secrets=include_secrets),
                status,
                {},
                _error(code, f"echo {_MARK}"),
            )

        assert caught.value.status == status


def test_the_repr_of_the_operation_shows_no_query() -> None:
    assert "secrets" not in repr(get_system(include_secrets=True))
