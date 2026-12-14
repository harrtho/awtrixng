"""Tests for the request that reads the configuration of the system."""

import json
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    SystemConfig,
    SystemUpdate,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.system import get_system, update_system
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


def _body(update: SystemUpdate) -> bytes:
    content = request_arguments(_config(), update_system(update))["content"]
    assert isinstance(content, bytes)
    return content


def test_the_update_is_a_put_with_a_json_body_and_no_query() -> None:
    operation = update_system(SystemUpdate(tz_name="Europe/Berlin"))

    assert operation.method == "PUT"
    assert operation.path == "/api/v1/system"
    assert dict(operation.query) == {}
    assert operation.json_body == {"tzName": "Europe/Berlin"}
    assert operation.requires is None
    assert operation.drops_capabilities is True
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "PUT"
    assert arguments["params"] is None
    assert arguments["headers"]["Content-Type"] == "application/json"


def test_only_the_fields_that_are_set_are_sent_under_their_wire_names() -> None:
    update = SystemUpdate(
        mqtt_host="broker.invalid", mqtt_port=1883, mqtt_enabled=True, pin_i2c_sda=4
    )

    assert json.loads(_body(update)) == {
        "mqttHost": "broker.invalid",
        "mqttPort": 1883,
        "mqttEnabled": True,
        "pinI2cSda": 4,
    }


def test_the_secrets_are_in_the_body_as_text_and_nowhere_else() -> None:
    update = SystemUpdate(
        wifi_pass=f"{_MARK}-wifi",
        mqtt_pass=SecretStr(f"{_MARK}-mqtt"),
        auth_pass=f"{_MARK}-auth",
        script_host_key=f"{_MARK}-key",
    )
    operation = update_system(update)

    assert _body(update) == (
        b'{"wifiPass":"MARKER-7731-xq-wifi","mqttPass":"MARKER-7731-xq-mqtt",'
        b'"authPass":"MARKER-7731-xq-auth","scriptHostKey":"MARKER-7731-xq-key"}'
    )
    assert _MARK not in repr(operation)
    assert _MARK not in repr(update)
    assert _MARK not in update.model_dump_json()
    assert _MARK not in str(operation.query)
    assert request_arguments(_config(), operation)["params"] is None


def test_a_secret_that_is_not_reached_by_a_field_is_not_revealed() -> None:
    update = SystemUpdate(hostname="clock")

    assert b"Pass" not in _body(update)
    assert b"*" not in _body(update)


def test_the_body_is_built_at_once_so_a_later_change_is_not_seen() -> None:
    update = SystemUpdate(hostname="clock")
    operation = update_system(update)

    update.hostname = "other"

    assert operation.json_body == {"hostname": "clock"}


@pytest.mark.parametrize(
    "update", [None, {}, {"hostname": "clock"}, "hostname", 1, SystemConfig()]
)
def test_an_update_of_another_type_is_refused_by_its_type(update: Any) -> None:
    with pytest.raises(ValueError, match="update must be a SystemUpdate") as caught:
        update_system(update)

    assert type(update).__name__ in str(caught.value)


def test_a_secret_text_in_place_of_the_update_is_not_shown() -> None:
    with pytest.raises(ValueError, match="update must be a SystemUpdate") as caught:
        update_system(f"{_MARK}-text")  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)


def test_an_update_that_sets_nothing_is_refused() -> None:
    with pytest.raises(ValueError, match="update sets nothing"):
        update_system(SystemUpdate())


@pytest.mark.parametrize(
    "name", ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]
)
def test_an_empty_secret_that_got_past_the_model_is_refused_with_the_field(
    name: str,
) -> None:
    fields: dict[str, Any] = {name: SecretStr("")}
    update = SystemUpdate.model_construct(**fields)
    other = SystemUpdate.model_construct(**fields, hostname="clock", mqtt_host=_MARK)

    for bad in (update, other):
        with pytest.raises(ValueError, match=f"{name} must not be empty") as caught:
            update_system(bad)

        assert _MARK not in str(caught.value)
        assert "cannot be cleared" in str(caught.value)


def test_an_update_that_was_changed_in_place_to_an_invalid_value_is_refused() -> None:
    update = SystemUpdate(hostname="clock", mqtt_host=f"{_MARK}-host")
    update.__dict__["mqtt_port"] = f"{_MARK}-port"
    update.model_fields_set.add("mqtt_port")

    with pytest.raises(ValueError, match="invalid value") as caught:
        update_system(update)

    assert _MARK not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_the_answer_of_a_change_is_a_system_config_without_secrets() -> None:
    config = read_answer(
        update_system(SystemUpdate(hostname="clock")),
        200,
        {},
        _answer(SYSTEM_LINUX),
    )

    assert isinstance(config, SystemConfig)
    assert config.mqtt_port == 8883
    assert config.wifi_pass is None
    assert config.script_host_key is None


def test_an_answer_that_holds_secrets_hides_them_all_the_same() -> None:
    config = read_answer(
        update_system(SystemUpdate(hostname="clock")),
        200,
        {},
        _answer({**SYSTEM_LINUX, **_SECRETS}),
    )

    assert _MARK not in repr(config)
    assert _MARK not in config.model_dump_json()


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "invalidPinConfig", BadRequestError),
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (415, "unsupportedMediaType", ApiError),
        (405, "methodNotAllowed", ApiError),
        (422, "validationFailed", InvalidValueError),
        (500, "internal", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_for_a_change(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(
            update_system(SystemUpdate(hostname="clock")),
            status,
            {},
            _error(code, f"echo {_MARK}"),
        )

    assert caught.value.status == status


def test_the_field_of_a_422_is_kept() -> None:
    body = json.dumps(
        {
            "error": {
                "code": "validationFailed",
                "message": "set mqttHost first",
                "field": "mqttHost",
            }
        }
    ).encode()

    with pytest.raises(InvalidValueError) as caught:
        read_answer(update_system(SystemUpdate(mqtt_enabled=True)), 422, {}, body)

    assert caught.value.field == "mqttHost"


@pytest.mark.parametrize(
    "content", [b"not json", b"", b"[]", b"null", _answer({"mqttPort": f"{_MARK}-x"})]
)
def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(update_system(SystemUpdate(hostname="clock")), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_the_repr_of_the_operation_shows_no_body() -> None:
    operation = update_system(SystemUpdate(wifi_pass=f"{_MARK}-wifi", hostname="clock"))

    assert "clock" not in repr(operation)
    assert _MARK not in repr(operation)


@pytest.mark.parametrize(
    "name", ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]
)
@pytest.mark.parametrize("empty", ["", SecretStr("")], ids=["str", "secret"])
def test_an_empty_secret_of_a_constructed_update_is_refused_with_the_field(
    name: str, empty: Any
) -> None:
    fields: dict[str, Any] = {name: empty}

    with pytest.raises(ValueError, match=f"{name} must not be empty") as caught:
        update_system(SystemUpdate.model_construct(**fields))

    assert "cannot be cleared" in str(caught.value)
    assert not isinstance(caught.value, AttributeError)


@pytest.mark.parametrize(
    "name", ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]
)
@pytest.mark.parametrize("bad", [5, 1.5, b"x", [], None, True])
def test_a_secret_of_a_constructed_update_that_is_no_text_is_a_value_error(
    name: str, bad: Any
) -> None:
    fields: dict[str, Any] = {name: bad, "hostname": "clock"}

    with pytest.raises(ValueError, match="invalid value") as caught:
        update_system(SystemUpdate.model_construct(**fields))

    assert not isinstance(caught.value, AttributeError)
