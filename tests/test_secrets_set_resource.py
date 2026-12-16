"""Tests for ``secrets.set`` of both clients."""

import inspect
import logging
from collections.abc import Mapping
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AsyncSecretsResource,
    AuthenticationError,
    ForbiddenError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    SecretsResource,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from tests.answers import LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/secrets/script-a"
_CAPABILITIES = "/api/v1/capabilities"
_MARK = "MARKER-5513-sk"
_NO_SECRET = {**TC002_CAPABILITIES, "secret": False}
_OPTION: dict[str, Any] = {"allow_web_ui_routes": True}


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
        return ok_answer()

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def sent(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


def _web_ui_names(request: httpx.Request) -> set[str]:
    return {
        name.lower()
        for name in request.headers
        if name.lower() == "origin" or name.lower().startswith("x-awtrix-")
    }


async def _set(clock: Driver, values: Any = None, name: Any = "script-a") -> None:
    await resolve(
        clock.client.secrets.set(name, {"api_key": "v"} if values is None else values)
    )


def test_set_takes_the_name_and_the_values() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        signature = inspect.signature(cls.set, eval_str=True)
        parameters = signature.parameters

        assert list(parameters) == ["self", "name", "values"]
        assert parameters["name"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["values"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["name"].annotation is str
        assert parameters["values"].annotation == Mapping[str, str | SecretStr]
        assert signature.return_annotation is None


def test_set_is_a_coroutine_function_only_on_the_async_client() -> None:
    assert not inspect.iscoroutinefunction(SecretsResource.set)
    assert inspect.iscoroutinefunction(AsyncSecretsResource.set)


def test_the_docstrings_name_the_option_the_erase_the_limits_and_the_secrets() -> None:
    for cls in (SecretsResource, AsyncSecretsResource):
        assert cls.set.__doc__ is not None
        doc = " ".join(cls.set.__doc__.split())
        assert "EXPERIMENTAL" in doc
        assert "allow_web_ui_routes=True" in doc
        assert "upstream description" in doc
        assert '``""`` erases the key' in doc
        assert "typed in again" in doc
        assert "512 bytes" in doc
        assert "16384 bytes" in doc
        assert "storage failed" in doc
        assert "never returns a value" in doc
        assert "nothing here asks for a confirmation" in doc
        assert "Seen on awtrix-linux" in doc
        assert "TC002" in doc


async def test_an_allowed_set_sends_one_put_with_the_body_the_marker_and_the_origin(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock, {"b": "1", "a": SecretStr("2")})

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.sent
    assert request.method == "PUT"
    assert request.url.query == b""
    assert request.content == b'{"b":"1","a":"2"}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["X-Awtrix-Secret"] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert _web_ui_names(request) == {"origin", "x-awtrix-secret"}


async def test_an_empty_text_and_an_empty_secret_are_sent_as_the_erase(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock, {"a": "", "b": SecretStr("")})

    assert handler.sent[0].content == b'{"a":"","b":""}'


async def test_the_mapping_is_read_when_the_call_is_made_or_awaited(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    values = {"a": "1"}

    pending = clock.client.secrets.set("script-a", values)
    values["a"] = "2"
    values["b"] = "3"
    await resolve(pending)

    # The synchronous client has sent the request by the call, the asynchronous
    # one builds it when the call is awaited.
    expected = b'{"a":"2","b":"3"}' if inspect.isawaitable(pending) else b'{"a":"1"}'
    assert [request.content for request in handler.sent] == [expected]


@pytest.mark.parametrize(
    ("host", "port", "origin"),
    [
        ("clock.invalid", 8080, "http://clock.invalid:8080"),
        ("clock.invalid:81", None, "http://clock.invalid:81"),
        ("[::1]", 8080, "http://[::1]:8080"),
        ("[::1]:8080", None, "http://[::1]:8080"),
        ("clock.invalid", None, "http://clock.invalid"),
    ],
)
async def test_the_origin_names_the_clock_with_its_port(
    connect: Connect, host: str, port: int | None, origin: str
) -> None:
    handler = _Clock()
    clock = connect(handler, host, port=port, **_OPTION)

    await _set(clock)

    (request,) = handler.sent
    assert request.headers["Origin"] == origin
    assert request.headers["Origin"] == "http://" + request.headers["Host"]


@pytest.mark.parametrize("options", [{}, {"allow_web_ui_routes": False}])
async def test_a_client_without_the_option_sends_nothing_and_reads_no_capabilities(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler, **options)

    with pytest.raises(WebUiRoutesDisabledError):
        await _set(clock, {"a": f"{_MARK}-v"})

    assert handler.requests == []


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("a/b", {"a": "v"}),
        (None, {"a": "v"}),
        ("script-a", None),
        ("script-a", []),
        ("script-a", {}),
        ("script-a", {"1a": "v"}),
        ("script-a", {"a" * 25: "v"}),
        ("script-a", {"a": 5}),
        ("script-a", {"a": None}),
        ("script-a", {"a": "x\ty"}),
        ("script-a", {"a": "x\n"}),
        ("script-a", {"a": "x\x7f"}),
        ("script-a", {"a": "a" * 513}),
        ("script-a", {"a": "ä" * 257}),
        ("script-a", {"a": "**********"}),
        ("script-a", {"a": "\ud800"}),
    ],
)
async def test_an_input_that_is_refused_sends_nothing_with_or_without_the_option(
    connect: Connect, name: Any, values: Any
) -> None:
    handler = _Clock()

    for options in ({}, _OPTION):
        clock = connect(handler, **options)
        with pytest.raises(ValueError):
            await resolve(clock.client.secrets.set(name, values))

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_the_capability_read_and_no_put(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=_NO_SECRET)
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _set(clock, {"a": f"{_MARK}-v"})

    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert caught.value.feature == "the API keys"
    assert _MARK not in str(caught.value)


async def test_a_clock_that_does_not_report_the_flag_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities={**LINUX_CAPABILITIES, "secret": False})
    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _set(clock)

    assert handler.paths == [_CAPABILITIES]


async def test_the_capabilities_stay_cached_after_a_change(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)

    await _set(clock)
    await _set(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_body_above_16384_bytes_is_refused_before_it_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    values = {f"k{index}": f"{_MARK}-" + "v" * 400 for index in range(40)}

    with pytest.raises(PayloadTooLargeError) as caught:
        await _set(clock, values)

    # Only the capabilities were read, and no request had the web UI headers.
    assert handler.paths == [_CAPABILITIES]
    assert _web_ui_names(handler.requests[0]) == set()
    assert "16384" in str(caught.value)
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_a_body_of_exactly_16384_bytes_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    # The braces and the 31 commas are 33 bytes, and each of the 32 entries has 8
    # bytes besides its value: 289 bytes in all.
    sizes = [503] * 31 + [502]
    assert sum(sizes) + 289 == 16384
    values = {f"k{index:02d}": "v" * size for index, size in enumerate(sizes)}

    await _set(clock, values)

    (request,) = handler.sent
    assert len(request.content) == 16384


async def test_a_busy_clock_is_asked_again_with_the_same_headers_and_body(
    connect: Connect,
) -> None:
    answers = [error_answer(503, "serviceBusy")]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        seen.append(request)
        return answers.pop(0) if answers else ok_answer()

    clock = connect(handler, **_OPTION)

    await _set(clock, {"a": "v", "b": SecretStr("w")})

    first, second = seen
    assert first.content == second.content == b'{"a":"v","b":"w"}'
    assert first.headers["X-Awtrix-Secret"] == second.headers["X-Awtrix-Secret"] == "1"
    assert first.headers["Origin"] == second.headers["Origin"]
    assert len(second.headers.get_list("Origin")) == 1
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (404, "notFound", NotFoundError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
    ],
)
async def test_the_errors_of_the_clock_are_raised_without_the_values(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler, **_OPTION)

    with pytest.raises(error) as caught:
        await _set(clock, {"a": f"{_MARK}-s"})

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.sent) == 1
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


async def test_a_404_after_the_flag_was_dropped_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    capabilities = [TC002_CAPABILITIES, _NO_SECRET]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=capabilities.pop(0))
        return error_answer(404, "notFound")

    clock = connect(handler, **_OPTION)

    with pytest.raises(UnsupportedFeatureError):
        await _set(clock)


async def test_the_values_are_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock(error_answer(500, "internalError"))
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    with pytest.raises(ApiError) as caught:
        await _set(clock, {"a": f"{_MARK}-p", "b": SecretStr(f"{_MARK}-s"), "c": ""})

    assert caplog.records
    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert f"{_MARK}-s" in handler.sent[0].content.decode()


async def test_a_logged_change_holds_no_value(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock()
    clock = connect(handler, **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    await _set(clock, {"a": f"{_MARK}-p", "b": SecretStr(f"{_MARK}-s")})

    assert caplog.records
    assert _MARK not in caplog.text


async def test_a_refused_input_is_not_logged_or_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(), **_OPTION)
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)

    with pytest.raises(ValueError) as caught:
        await _set(clock, {"a": f"{_MARK}\t"})

    assert _MARK not in caplog.text
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
