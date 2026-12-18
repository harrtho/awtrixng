"""Tests for the requests about the API keys of the clock."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    InvalidResponseError,
    NotFoundError,
    SecretStatus,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.requirements import is_met
from awtrixng._requests.secrets import get_secret_keys, list_secret_apps
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET
from awtrixng.models.capabilities import Capabilities
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES

_MARK = "MARKER-5513-sk"
_PATH = "/api/v1/secrets"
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


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str) -> bytes:
    return json.dumps({"error": {"code": code, "message": "reason"}}).encode()


def test_the_list_is_a_get_without_a_body_a_query_or_a_header() -> None:
    operation = list_secret_apps()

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


def test_the_list_needs_the_flag_secret_and_tc002_or_linux() -> None:
    requirement = list_secret_apps().requires

    assert requirement is not None
    assert requirement.feature == "the API keys"
    assert requirement.platforms == frozenset({"tc002", "linux"})
    assert requirement.flags == {"secret"}


def test_the_list_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        list_secret_apps(1)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "answer", [ESP32_CAPABILITIES, {**LINUX_CAPABILITIES, "secret": False}]
)
def test_a_clock_without_the_flag_does_not_meet_the_requirement(
    answer: dict[str, object],
) -> None:
    requirement = list_secret_apps().requires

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
    requirement = list_secret_apps().requires
    with_flag = Capabilities.model_validate(
        {**LINUX_CAPABILITIES, "secret": True, "platform": {"id": platform}}
    )

    assert requirement is not None
    assert is_met(requirement, with_flag) is met


def test_tc002_without_the_flag_does_not_meet_the_requirement() -> None:
    requirement = list_secret_apps().requires
    without_flag = Capabilities.model_validate({**TC002_CAPABILITIES, "secret": False})

    assert requirement is not None
    assert not is_met(requirement, without_flag)


def test_the_answer_is_the_list_of_the_names_in_the_order_of_the_clock() -> None:
    names = read_answer(
        list_secret_apps(), 200, {}, _answer({"apps": ["script-b", "script-a"]})
    )

    assert names == ["script-b", "script-a"]


def test_an_empty_list_is_an_answer() -> None:
    assert read_answer(list_secret_apps(), 200, {}, _answer({"apps": []})) == []


def test_the_names_are_not_checked_against_the_rule_of_the_name_of_an_app() -> None:
    names = ["a.b", "", "x" * 40, "a/b"]

    assert read_answer(list_secret_apps(), 200, {}, _answer({"apps": names})) == names


def test_other_keys_of_the_answer_are_ignored() -> None:
    answer = _answer({"apps": ["script-a"], "other": 1})

    assert read_answer(list_secret_apps(), 200, {}, answer) == ["script-a"]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'["script-a"]',
        b'"text"',
        b"{}",
        b"not json",
        b'{"apps": ',
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"apps": None}),
        _answer({"apps": _MARK}),
        _answer({"apps": {"a": _MARK}}),
        _answer({"apps": [_MARK, 1]}),
        _answer({"apps": [None]}),
        _answer({"apps": [[_MARK]]}),
        _answer({"apps": [{"name": _MARK}]}),
    ],
)
def test_an_answer_that_is_no_list_is_an_invalid_response_without_values(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(list_secret_apps(), 200, {}, content)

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
        read_answer(list_secret_apps(), status, {}, _error(code))

    assert caught.value.status == status


# The keys of one script.


def _key(**changes: Any) -> dict[str, Any]:
    return {
        "key": "api_key",
        "label": "API key",
        "help": "",
        "set": False,
        "hosts": ["api.example.invalid"],
        **changes,
    }


def test_the_keys_of_one_script_are_a_get_without_a_body_a_query_or_a_header() -> None:
    operation = get_secret_keys("script-a")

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


def test_the_keys_of_one_script_need_the_flag_secret_and_tc002_or_linux() -> None:
    requirement = get_secret_keys("script-a").requires

    assert requirement is not None
    assert requirement.feature == "the API keys"
    assert requirement.platforms == frozenset({"tc002", "linux"})
    assert requirement.flags == {"secret"}


@pytest.mark.parametrize("name", ["a", "script-a", "Script_1", "a" * 32, "9"])
def test_a_name_that_follows_the_rule_of_an_app_is_put_into_the_path(
    name: str,
) -> None:
    assert get_secret_keys(name).path == f"{_PATH}/{name}"


@pytest.mark.parametrize("name", [*_BAD_NAMES, *_NOT_TEXT])
def test_a_name_that_is_refused_raises_value_error_before_a_request_is_built(
    name: object,
) -> None:
    with pytest.raises(ValueError, match="name") as caught:
        get_secret_keys(name)  # type: ignore[arg-type]

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


@pytest.mark.parametrize("name", ["active", "next", "previous", "order"])
def test_a_reserved_word_may_be_named_in_the_message(name: str) -> None:
    with pytest.raises(ValueError, match=name):
        get_secret_keys(name)


def test_the_keys_of_one_script_take_one_argument() -> None:
    with pytest.raises(TypeError):
        get_secret_keys()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        get_secret_keys("a", "b")  # type: ignore[call-arg]


def test_the_answer_is_a_secret_status() -> None:
    body = {"keys": [_key(), _key(key="other", set=True, label="")]}

    status = read_answer(get_secret_keys("script-a"), 200, {}, _answer(body))

    assert isinstance(status, SecretStatus)
    assert [key.key for key in status.keys] == ["api_key", "other"]
    assert [key.is_set for key in status.keys] == [False, True]
    assert status.invalid is None


def test_an_answer_with_only_the_reason_is_a_status_without_keys() -> None:
    body = {"invalid": "@secret: hosts needs 1-8 hosts"}

    status = read_answer(get_secret_keys("script-a"), 200, {}, _answer(body))

    assert status.keys == []
    assert status.invalid == "@secret: hosts needs 1-8 hosts"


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
        _answer({"keys": [_key(set=_MARK)]}),
        _answer({"keys": [_key(hosts=_MARK)]}),
        _answer({"keys": [{"key": _MARK}]}),
        _answer({"keys": _MARK}),
        _answer({"apps": [_MARK]}),
        _answer({"other": _MARK}),
    ],
)
def test_an_answer_that_is_no_status_is_an_invalid_response_without_values(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_secret_keys("script-a"), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert f"{_PATH}/script-a" in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("message", ["no @secret line", "unknown route"])
def test_both_404_answers_are_not_found_errors(message: str) -> None:
    body = json.dumps({"error": {"code": "notFound", "message": message}}).encode()

    with pytest.raises(NotFoundError) as caught:
        read_answer(get_secret_keys("script-a"), 404, {}, body)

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
def test_the_other_errors_of_the_clock_are_raised_for_one_script(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(get_secret_keys("script-a"), status, {}, _error(code))

    assert caught.value.status == status
