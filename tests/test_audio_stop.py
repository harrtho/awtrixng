"""Tests for ``audio.stop`` of both clients."""

from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    UnavailableError,
)
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/audio/stop"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _stop(clock: Driver, *arguments: Any) -> object:
    return await resolve(clock.client.audio.stop(*arguments))


async def test_stopping_everything_sends_an_empty_object(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _stop(clock)

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/audio/stop"
    assert request.read() == b"{}"
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_none_stops_everything_as_well(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _stop(clock, None)

    assert handler.requests[0].read() == b"{}"


@pytest.mark.parametrize("group", ["alert", "app", "radio"])
async def test_a_group_is_sent_alone(connect: Connect, group: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _stop(clock, group)

    (request,) = handler.requests
    assert request.read() == f'{{"group":"{group}"}}'.encode()
    assert request.url.query == b""


async def test_no_capabilities_are_read_before_a_stop(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _stop(clock, "radio")

    assert [r.url.path for r in handler.requests] == [_PATH]


@pytest.mark.parametrize(
    "group", ["x", "", "ALERT", "Alert", " alert", "alert ", True, False, 1, 0, b"app"]
)
async def test_another_group_is_refused_and_nothing_is_sent(
    connect: Connect, group: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError) as caught:
        await _stop(clock, group)

    assert handler.requests == []
    assert str(caught.value) == "group must be 'alert', 'app', 'radio' or None"


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_raises_and_is_sent_once(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _stop(clock, "alert")

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_refused_group_of_the_clock_names_its_field(connect: Connect) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "must be alert, app or radio",
            "field": "group",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(InvalidValueError) as caught:
        await _stop(clock, "alert")

    assert caught.value.field == "group"


async def test_a_busy_clock_is_retried_and_then_given_up_on(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(retried)

    await _stop(clock)

    assert len(retried.requests) == 2
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _stop(other)
    assert len(busy.requests) == 3


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _stop(clock)

    assert len(handler.requests) == 1
