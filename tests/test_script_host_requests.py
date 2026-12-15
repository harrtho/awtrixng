"""Tests for the request that reads the status of the script host."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    ScriptHostOffer,
    ScriptHostStatus,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.script_host import get_script_host
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-5519-zk"
_PATH = "/api/v1/scripthost"
_NOT_BOOLS: list[Any] = [None, 0, 1, "", "1", "yes", "True", [], {}, 1.0, b"1"]
_PAIRED = {
    "mode": "remote",
    "host": "host.invalid:9",
    "link": "notFound",
    "offers": [],
}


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


def test_the_request_is_a_get_without_a_body_and_without_a_query_by_default() -> None:
    operation = get_script_host()

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_request_needs_an_esp32_an_esp32s3_or_linux_and_no_flag() -> None:
    requirement = get_script_host().requires

    assert requirement is not None
    assert requirement.feature == "the script host status"
    assert requirement.platforms == {"esp32", "esp32s3", "linux"}
    assert requirement.flags == frozenset()


def test_false_sends_no_query_at_all_and_never_secrets_zero() -> None:
    operation = get_script_host(include_secrets=False)

    assert dict(operation.query) == {}
    assert "secrets" not in repr(operation)
    assert request_arguments(_config(), operation)["params"] is None


def test_true_sends_exactly_secrets_equals_one() -> None:
    operation = get_script_host(include_secrets=True)

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {"secrets": "1"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert request_arguments(_config(), operation)["params"] == {"secrets": "1"}


def test_the_request_has_no_positional_arguments() -> None:
    with pytest.raises(TypeError):
        get_script_host(True)  # type: ignore[call-arg]


@pytest.mark.parametrize("value", _NOT_BOOLS)
def test_an_include_secrets_that_is_no_bool_is_refused_without_its_value(
    value: Any,
) -> None:
    with pytest.raises(ValueError, match="include_secrets must be a bool") as caught:
        get_script_host(include_secrets=value)

    assert type(caught.value) is ValueError
    assert str(caught.value) == (
        f"include_secrets must be a bool, not {type(value).__name__}"
    )


def test_the_refusal_of_a_secret_text_does_not_show_it() -> None:
    with pytest.raises(ValueError, match="include_secrets") as caught:
        get_script_host(include_secrets=_MARK)  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)


def test_the_repr_of_the_operation_shows_no_query() -> None:
    assert "secrets" not in repr(get_script_host(include_secrets=True))


def test_the_answer_is_a_script_host_status() -> None:
    status = read_answer(get_script_host(), 200, {}, _answer(_PAIRED))

    assert isinstance(status, ScriptHostStatus)
    assert status.mode == "remote"
    assert status.link == "notFound"
    assert status.key is None


def test_the_answer_with_the_key_and_offers_is_read() -> None:
    body = {
        **_PAIRED,
        "link": "up",
        "key": f"{_MARK}-key",
        "offers": [{"name": "bench", "address": "192.0.2.7", "port": 8765}],
    }

    status = read_answer(get_script_host(include_secrets=True), 200, {}, _answer(body))

    assert status.key is not None
    assert status.key.get_secret_value() == f"{_MARK}-key"
    assert status.offers == [
        ScriptHostOffer(name="bench", address="192.0.2.7", port=8765)
    ]
    assert _MARK not in repr(status)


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
        _answer({"mode": "off", "host": "", "link": "off"}),
        _answer({"host": "", "link": "off", "offers": []}),
    ],
)
def test_an_answer_that_is_no_status_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_script_host(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        {**_PAIRED, "mode": [_MARK]},
        {**_PAIRED, "host": {"a": _MARK}},
        {**_PAIRED, "link": 5, "key": f"{_MARK}-key"},
        {**_PAIRED, "offers": f"{_MARK}-offers"},
        {**_PAIRED, "offers": [{"name": _MARK, "address": "a", "port": f"{_MARK}-p"}]},
        {**_PAIRED, "key": [_MARK]},
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: dict[str, Any],
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_script_host(include_secrets=True), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
        (418, "teapot", ApiError),
    ],
)
@pytest.mark.parametrize("include_secrets", [False, True])
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError], include_secrets: bool
) -> None:
    with pytest.raises(error) as caught:
        read_answer(
            get_script_host(include_secrets=include_secrets),
            status,
            {},
            _error(code, "only from this device's web page"),
        )

    assert caught.value.status == status
