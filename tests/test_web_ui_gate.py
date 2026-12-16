"""Tests that both clients send the web UI headers only when they are allowed."""

import logging
from typing import Any

import httpx
import pytest

from awtrixng import ForbiddenError, WebUiRoutesDisabledError
from awtrixng._requests.base import Operation, Requirement, parse_ok
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_MARKER = "X-Awtrix-Test"
_PASSWORD = "pass-hunter2"
_REQUIREMENT = Requirement("the gamepad", frozenset({"tc002"}), frozenset({"gamepad"}))
_GATED = Operation(
    method="POST", path="/gated", parse=parse_ok, web_ui_header=_MARKER, json_body={}
)
_FREE = Operation(method="POST", path="/free", parse=parse_ok, json_body={})


class _Clock:
    """A handler that keeps the requests and answers like a clock."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.answers:
            return self.answers.pop(0)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return ok_answer()

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


def _web_ui_names(request: httpx.Request) -> set[str]:
    return {
        name.lower()
        for name in request.headers
        if name.lower() == "origin" or name.lower().startswith("x-awtrix-")
    }


@pytest.mark.parametrize("options", [{}, {"allow_web_ui_routes": False}])
async def test_refused_operation_sends_nothing(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler, **options)

    with pytest.raises(WebUiRoutesDisabledError):
        await clock.send(_GATED)

    assert handler.requests == []


async def test_refused_operation_reads_no_capabilities(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    operation = Operation(
        method="POST",
        path="/gated",
        parse=parse_ok,
        web_ui_header=_MARKER,
        requires=_REQUIREMENT,
    )

    with pytest.raises(WebUiRoutesDisabledError):
        await clock.send(operation)

    assert handler.requests == []


async def test_refused_operation_is_not_checked_against_the_cache(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=ESP32_CAPABILITIES))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())
    operation = Operation(
        method="POST",
        path="/gated",
        parse=parse_ok,
        web_ui_header=_MARKER,
        requires=_REQUIREMENT,
    )

    with pytest.raises(WebUiRoutesDisabledError):
        await clock.send(operation)

    assert handler.paths == [_CAPABILITIES]


async def test_refused_operation_does_not_check_the_size_of_its_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    operation = Operation(
        method="POST",
        path="/gated",
        parse=parse_ok,
        web_ui_header=_MARKER,
        json_body={"key": "a" * 9000},
    )

    with pytest.raises(WebUiRoutesDisabledError):
        await clock.send(operation)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("host", "port"),
    [
        ("clock.invalid", None),
        ("clock.invalid:8080", None),
        ("clock.invalid", 81),
        ("http://Clock.Invalid", None),
        ("192.168.1.20", None),
        ("192.168.1.20:81", None),
        ("[::1]", None),
        ("[::1]:8080", None),
        ("uhr-küche.local", None),
        ("uhr-küche.local:8080", None),
    ],
)
async def test_allowed_operation_sends_the_marker_and_the_origin(
    connect: Connect, host: str, port: int | None
) -> None:
    handler = _Clock()
    clock = connect(handler, host, port=port, allow_web_ui_routes=True)

    await clock.send(_GATED)

    (request,) = handler.requests
    assert request.headers[_MARKER] == "1"
    assert request.headers["Origin"] == "http://" + request.headers["Host"]
    assert len(request.headers.get_list("Origin")) == 1
    assert len(request.headers.get_list(_MARKER)) == 1


async def test_capability_request_carries_no_web_ui_header(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=True)
    operation = Operation(
        method="POST",
        path="/gated",
        parse=parse_ok,
        web_ui_header=_MARKER,
        requires=_REQUIREMENT,
    )

    await clock.send(operation)

    capabilities, gated = handler.requests
    assert capabilities.url.path == _CAPABILITIES
    assert _web_ui_names(capabilities) == set()
    assert _web_ui_names(gated) == {"origin", _MARKER.lower()}


async def test_busy_clock_is_asked_again_with_the_same_headers(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, allow_web_ui_routes=True)

    await clock.send(_GATED)

    assert len(handler.requests) == 2
    for request in handler.requests:
        assert request.headers[_MARKER] == "1"
        assert request.headers.get_list("Origin") == ["http://clock.invalid"]


async def test_same_operation_twice_adds_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=True)

    await clock.send(_GATED)
    await clock.send(_GATED)

    assert dict(_GATED.headers) == {}
    first, second = handler.requests
    assert first.headers.get_list("Origin") == second.headers.get_list("Origin")
    assert first.headers.get_list(_MARKER) == second.headers.get_list(_MARKER)
    assert len(second.headers.get_list(_MARKER)) == 1


async def test_single_attempt_sends_the_headers_when_allowed(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=True)

    await resolve(clock.client._attempt(_GATED))

    (request,) = handler.requests
    assert request.headers[_MARKER] == "1"
    assert request.headers["Origin"] == "http://clock.invalid"


async def test_single_attempt_is_refused_when_not_allowed(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(WebUiRoutesDisabledError):
        await resolve(clock.client._attempt(_GATED))

    assert handler.requests == []


@pytest.mark.parametrize("allowed", [False, True])
async def test_other_operations_send_no_web_ui_header(
    connect: Connect, allowed: bool
) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=allowed)

    await clock.send(_FREE)

    (request,) = handler.requests
    assert _web_ui_names(request) == set()


@pytest.mark.parametrize("name", ["Origin", "origin", _MARKER.upper()])
async def test_conflicting_headers_stop_the_request(
    connect: Connect, name: str
) -> None:
    handler = _Clock()
    clock = connect(handler, allow_web_ui_routes=True)
    operation = Operation(
        method="POST",
        path="/gated",
        parse=parse_ok,
        web_ui_header=_MARKER,
        headers={name: "hunter2"},
    )

    with pytest.raises(ValueError, match="must not hold") as caught:
        await clock.send(operation)

    assert "hunter2" not in str(caught.value)
    assert handler.requests == []


async def test_credentials_are_sent_with_the_web_ui_headers(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(
        handler, username="admin", password=_PASSWORD, allow_web_ui_routes=True
    )

    await clock.send(_GATED)

    (request,) = handler.requests
    assert request.headers["Authorization"].startswith("Basic ")
    assert request.headers[_MARKER] == "1"


async def test_refusal_does_not_show_the_password(connect: Connect) -> None:
    clock = connect(username="admin", password=_PASSWORD)

    with pytest.raises(WebUiRoutesDisabledError) as caught:
        await clock.send(_GATED)

    assert _PASSWORD not in f"{caught.value!s} {caught.value!r}"


async def test_refused_origin_is_a_forbidden_error(connect: Connect) -> None:
    handler = _Clock(error_answer(403, "forbiddenOrigin"))
    clock = connect(handler, allow_web_ui_routes=True)

    with pytest.raises(ForbiddenError):
        await clock.send(_GATED)

    assert len(handler.requests) == 1


async def test_header_names_are_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, allow_web_ui_routes=True)

    await clock.send(_GATED)

    assert caplog.records
    shown = caplog.text.lower()
    assert "origin" not in shown
    assert _MARKER.lower() not in shown


@pytest.mark.parametrize("flag", [1, "yes", None])
async def test_flag_that_is_not_a_bool_is_rejected(connect: Connect, flag: Any) -> None:
    with pytest.raises(TypeError):
        connect(allow_web_ui_routes=flag)
