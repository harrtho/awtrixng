"""Tests for ``script_host.status`` of both clients."""

import inspect
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AsyncScriptHostResource,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    ScriptHostResource,
    ScriptHostStatus,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, SyncDriver, error_answer, resolve

_PATH = "/api/v1/scripthost"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-5519-zk"
_KEY = f"{_MARK}-key"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
_ALLOWED = [ESP32_CAPABILITIES, _ESP32S3, LINUX_CAPABILITIES, _NEWER]
_ALLOWED_IDS = ["esp32", "esp32s3", "linux", "unknown"]
_UNPAIRED: dict[str, Any] = {"mode": "off", "host": "", "link": "off", "offers": []}
_PAIRED: dict[str, Any] = {
    "mode": "remote",
    "host": "host.invalid:9",
    "link": "notFound",
    "offers": [],
}


class _Clock:
    """A handler that gives the key only if the secrets are asked for."""

    def __init__(
        self,
        answer: httpx.Response | None = None,
        capabilities: dict[str, Any] = LINUX_CAPABILITIES,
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
        body = dict(_PAIRED)
        if "secrets" in request.url.params:
            body["key"] = _KEY
        return httpx.Response(200, json=body)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


async def _status(clock: Driver, **arguments: Any) -> ScriptHostStatus:
    return await resolve(clock.client.script_host.status(**arguments))


@pytest.mark.parametrize("name", ["ScriptHostResource", "AsyncScriptHostResource"])
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resources_have_no_other_methods_than_status_and_act() -> None:
    for cls in (ScriptHostResource, AsyncScriptHostResource):
        methods = {
            name
            for name, member in inspect.getmembers(cls)
            if not name.startswith("_") and callable(member)
        }

        assert methods == {"status", "act"}


def test_include_secrets_is_a_keyword_only_argument_that_defaults_to_false() -> None:
    for cls in (ScriptHostResource, AsyncScriptHostResource):
        signature = inspect.signature(cls.status, eval_str=True)
        parameter = signature.parameters["include_secrets"]

        assert list(signature.parameters) == ["self", "include_secrets"]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is False
        assert parameter.annotation is bool
        assert signature.return_annotation is ScriptHostStatus


def test_the_coroutine_is_async_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(ScriptHostResource.status)
    assert inspect.iscoroutinefunction(AsyncScriptHostResource.status)


def test_the_docstring_says_that_the_feature_is_experimental() -> None:
    for cls in (ScriptHostResource, AsyncScriptHostResource):
        assert cls.status.__doc__ is not None
        assert "EXPERIMENTAL" in cls.status.__doc__


async def test_the_clients_have_the_resource_of_their_kind(connect: Connect) -> None:
    clock = connect()

    expected = (
        ScriptHostResource if isinstance(clock, SyncDriver) else AsyncScriptHostResource
    )
    assert type(clock.client.script_host) is expected


async def test_a_read_sends_one_get_without_a_query_by_default(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    status = await _status(clock)

    assert isinstance(status, ScriptHostStatus)
    (request,) = handler.sent
    assert request.method == "GET"
    assert request.url.path == _PATH
    assert request.url.query == b""
    assert request.content == b""
    assert status.key is None
    assert status.link == "notFound"


async def test_false_sends_no_query(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _status(clock, include_secrets=False)

    (request,) = handler.sent
    assert request.url.query == b""
    assert "secrets" not in str(request.url)


async def test_true_sends_exactly_secrets_equals_one_and_returns_the_key(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    status = await _status(clock, include_secrets=True)

    (request,) = handler.sent
    assert request.url.query == b"secrets=1"
    assert request.method == "GET"
    assert status.key is not None
    assert status.key.get_secret_value() == _KEY
    assert _MARK not in repr(status)
    assert _MARK not in status.model_dump_json()


async def test_the_capabilities_are_read_once_and_then_the_status(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _status(clock)
    await _status(clock, include_secrets=True)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize("include_secrets", [False, True])
async def test_a_tc002_is_refused_before_any_request_for_the_status(
    connect: Connect, include_secrets: bool
) -> None:
    handler = _Clock(capabilities=TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _status(clock, include_secrets=include_secrets)

    assert handler.paths == [_CAPABILITIES]
    assert caught.value.feature == "the script host status"
    assert caught.value.platform == "tc002"
    assert str(caught.value) == (
        "the script host status is not supported on platform tc002"
    )


@pytest.mark.parametrize("answer", _ALLOWED, ids=_ALLOWED_IDS)
async def test_the_platforms_of_the_decision_and_unknown_ones_are_sent_to(
    connect: Connect, answer: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=answer)
    clock = connect(handler)

    await _status(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_no_capability_flag_is_needed(connect: Connect) -> None:
    capabilities = {"platform": {"id": "linux"}}
    handler = _Clock(capabilities=capabilities)
    clock = connect(handler)

    await _status(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


@pytest.mark.parametrize("value", [None, 0, 1, "", "1", "yes", [], 1.0])
async def test_an_include_secrets_that_is_no_bool_raises_before_any_request(
    connect: Connect, value: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="include_secrets must be a bool") as caught:
        await _status(clock, include_secrets=value)

    assert handler.requests == []
    assert type(value).__name__ in str(caught.value)


async def test_a_secret_text_as_include_secrets_is_not_shown(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="include_secrets") as caught:
        await _status(clock, include_secrets=_MARK)

    assert handler.requests == []
    assert _MARK not in str(caught.value)


async def test_include_secrets_cannot_be_given_by_position(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.script_host.status(True))  # type: ignore[call-arg]

    assert handler.requests == []


async def test_a_busy_clock_is_asked_again(connect: Connect) -> None:
    answers = [error_answer(503, "serviceBusy")]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        return answers.pop(0) if answers else httpx.Response(200, json=_UNPAIRED)

    clock = connect(handler)

    assert (await _status(clock)).mode == "off"
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
    ],
)
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_errors_of_the_clock_are_raised(
    connect: Connect,
    status: int,
    code: str,
    error: type[ApiError],
    include_secrets: bool,
) -> None:
    clock = connect(_Clock(error_answer(status, code)))

    with pytest.raises(error) as caught:
        await _status(clock, include_secrets=include_secrets)

    assert caught.value.status == status


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, content=b"not json"),
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, json=[]),
        lambda: httpx.Response(200, json=None),
        lambda: httpx.Response(200, json={"mode": "off"}),
        lambda: httpx.Response(200, json={**_PAIRED, "mode": [_MARK], "key": _KEY}),
        lambda: httpx.Response(200, text=f"<html>{_MARK}</html>"),
    ],
    ids=["text", "empty", "array", "null", "missing", "wrong-type", "html"],
)
async def test_an_answer_that_cannot_be_read_is_an_invalid_response_without_values(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_Clock(answer()))

    with pytest.raises(InvalidResponseError) as caught:
        await _status(clock, include_secrets=True)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
