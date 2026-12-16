"""Tests for the requests about the script sign-ins of the clock."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    OAuthList,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.oauth import list_sign_ins
from awtrixng._requests.requirements import is_met
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET
from awtrixng.models.capabilities import Capabilities
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES

_MARK = "MARKER-3317-os"
_PATH = "/api/v1/oauth"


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


def _status(**changes: Any) -> dict[str, Any]:
    return {
        "name": "script-a",
        "provider": "accounts.example.invalid",
        "scope": "read",
        "pkce": True,
        "clientId": "",
        "clientSecretSet": False,
        "state": "signedOut",
        **changes,
    }


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str) -> bytes:
    return json.dumps({"error": {"code": code, "message": "reason"}}).encode()


def test_the_list_is_a_get_without_a_body_a_query_or_a_header() -> None:
    operation = list_sign_ins()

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
    assert arguments["headers"] == {}


def test_the_list_needs_the_flag_oauth_and_no_platform() -> None:
    requirement = list_sign_ins().requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.platforms == frozenset()
    assert requirement.flags == {"oauth"}


def test_the_list_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        list_sign_ins(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("answer", [ESP32_CAPABILITIES, LINUX_CAPABILITIES])
def test_a_clock_without_the_flag_does_not_meet_the_requirement(
    answer: dict[str, object],
) -> None:
    requirement = list_sign_ins().requires

    assert requirement is not None
    assert not is_met(requirement, Capabilities.model_validate(answer))


@pytest.mark.parametrize("platform", ["esp32", "esp32s3", "linux", "tc002", "other"])
def test_the_flag_decides_and_the_platform_does_not(platform: str) -> None:
    requirement = list_sign_ins().requires
    with_flag = Capabilities.model_validate(
        {**LINUX_CAPABILITIES, "oauth": True, "platform": {"id": platform}}
    )
    without_flag = Capabilities.model_validate(
        {**TC002_CAPABILITIES, "oauth": False, "platform": {"id": platform}}
    )

    assert requirement is not None
    assert is_met(requirement, with_flag)
    assert not is_met(requirement, without_flag)


def test_the_answer_is_an_oauth_list() -> None:
    body = {
        "redirectUri": "https://redirect.example.invalid/callback",
        "apps": [_status(), _status(name="script-b", invalid="@oauth: broken")],
    }

    listed = read_answer(list_sign_ins(), 200, {}, _answer(body))

    assert isinstance(listed, OAuthList)
    assert listed.redirect_uri == "https://redirect.example.invalid/callback"
    assert [status.name for status in listed.apps] == ["script-a", "script-b"]
    assert listed.apps[1].invalid == "@oauth: broken"


def test_an_empty_list_is_an_answer() -> None:
    listed = read_answer(
        list_sign_ins(), 200, {}, _answer({"redirectUri": "x", "apps": []})
    )

    assert listed.apps == []


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"{}",
        b"not json",
        b'{"a": ',
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"redirectUri": 1, "apps": []}),
        _answer({"redirectUri": "x"}),
        _answer({"redirectUri": "x", "apps": [_status(pkce=_MARK)]}),
        _answer({"redirectUri": "x", "apps": [_status(clientId=[_MARK])]}),
        _answer({"redirectUri": "x", "apps": [{"name": _MARK}]}),
    ],
)
def test_an_answer_that_is_no_list_is_an_invalid_response_without_values(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(list_sign_ins(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_raised(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(list_sign_ins(), status, {}, _error(code))

    assert caught.value.status == status
