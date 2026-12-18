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
    OAuthStatus,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.oauth import get_sign_in, list_sign_ins
from awtrixng._requests.requirements import is_met
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET
from awtrixng.models.capabilities import Capabilities
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES

_MARK = "MARKER-3317-os"
_PATH = "/api/v1/oauth"
_BAD_NAMES = [
    "",
    "a b",
    "a/b",
    "a\\b",
    "..",
    ".",
    "a.b",
    "ä",
    "a" * 33,
    "active",
    "next",
    "previous",
    "order",
    f"{_MARK}/x",
    f"{_MARK} x",
    "a\x00",
]
_NOT_TEXT = [None, 5, b"name", ["name"], 1.5, True]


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


def test_the_list_needs_the_flag_oauth_and_tc002_or_linux() -> None:
    requirement = list_sign_ins().requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.platforms == frozenset({"tc002", "linux"})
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


@pytest.mark.parametrize(
    ("platform", "met"),
    [
        ("esp32", False),
        ("esp32s3", False),
        ("tc002", True),
        ("linux", True),
        ("other", True),
    ],
)
def test_the_platform_and_the_flag_decide(platform: str, met: bool) -> None:
    requirement = list_sign_ins().requires
    with_flag = Capabilities.model_validate(
        {**LINUX_CAPABILITIES, "oauth": True, "platform": {"id": platform}}
    )

    assert requirement is not None
    assert is_met(requirement, with_flag) is met


def test_tc002_without_the_flag_does_not_meet_the_requirement() -> None:
    requirement = list_sign_ins().requires
    without_flag = Capabilities.model_validate({**TC002_CAPABILITIES, "oauth": False})

    assert requirement is not None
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


# The sign-in of one script.


def test_one_sign_in_is_a_get_without_a_body_a_query_or_a_header() -> None:
    operation = get_sign_in("script-a")

    assert operation.method == "GET"
    assert operation.path == f"{_PATH}/script-a"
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


def test_one_sign_in_needs_the_flag_oauth_and_tc002_or_linux() -> None:
    requirement = get_sign_in("script-a").requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.platforms == frozenset({"tc002", "linux"})
    assert requirement.flags == {"oauth"}


@pytest.mark.parametrize("name", ["a", "script-a", "Script_1", "a" * 32, "9"])
def test_a_name_that_follows_the_rule_of_an_app_is_put_into_the_path(
    name: str,
) -> None:
    assert get_sign_in(name).path == f"{_PATH}/{name}"


@pytest.mark.parametrize("name", [*_BAD_NAMES, *_NOT_TEXT])
def test_a_name_that_is_refused_raises_value_error_before_a_request_is_built(
    name: object,
) -> None:
    with pytest.raises(ValueError, match="name") as caught:
        get_sign_in(name)  # type: ignore[arg-type]

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


@pytest.mark.parametrize("name", ["active", "next", "previous", "order"])
def test_a_reserved_word_may_be_named_in_the_message(name: str) -> None:
    with pytest.raises(ValueError, match=name):
        get_sign_in(name)


def test_one_sign_in_takes_one_argument() -> None:
    with pytest.raises(TypeError):
        get_sign_in()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        get_sign_in("a", "b")  # type: ignore[call-arg]


def test_the_answer_is_an_oauth_status() -> None:
    status = read_answer(get_sign_in("script-a"), 200, {}, _answer(_status()))

    assert isinstance(status, OAuthStatus)
    assert status.name == "script-a"
    assert status.error is None


def test_a_status_with_an_error_and_an_invalid_line_is_read() -> None:
    body = _status(state="error", error="no connection", invalid="@oauth: broken")

    status = read_answer(get_sign_in("script-a"), 200, {}, _answer(body))

    assert status.state == "error"
    assert status.error == "no connection"
    assert status.invalid == "@oauth: broken"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"{}",
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
        _answer(_status(pkce=_MARK)),
        _answer(_status(clientSecretSet=[_MARK])),
        _answer({"name": _MARK}),
        _answer({"redirectUri": "x", "apps": []}),
    ],
)
def test_an_answer_that_is_no_status_is_an_invalid_response_without_values(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_sign_in("script-a"), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert f"{_PATH}/script-a" in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("message", ["no @oauth line", "unknown route"])
def test_both_404_answers_are_not_found_errors(message: str) -> None:
    body = json.dumps({"error": {"code": "notFound", "message": message}}).encode()

    with pytest.raises(NotFoundError) as caught:
        read_answer(get_sign_in("script-a"), 404, {}, body)

    assert caught.value.status == 404
    assert caught.value.code == "notFound"


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
def test_the_other_errors_of_the_clock_are_raised_for_one_sign_in(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(get_sign_in("script-a"), status, {}, _error(code))

    assert caught.value.status == status
