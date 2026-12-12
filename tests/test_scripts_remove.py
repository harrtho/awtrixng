"""Tests for ``scripts.remove`` of both clients."""

import inspect
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncScriptsResource,
    ForbiddenError,
    NotFoundError,
    RequestTimeout,
    ScriptsResource,
)
from tests.clients import Connect, error_answer, ok_answer, resolve

_APP = "/api/v1/apps/clock"
_SOUNDS = "/api/v1/apps/script/clock/sounds"
_SECRET = "SECRET VALUE 7731"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    @property
    def sent(self) -> list[tuple[str, str]]:
        return [(request.method, request.url.path) for request in self.requests]


def _refused(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


async def _remove(clock: Any, name: Any = "clock", **options: Any) -> object:
    return await resolve(clock.client.scripts.remove(name, **options))


def test_the_signature_is_the_same_on_both_clients() -> None:
    for cls in (ScriptsResource, AsyncScriptsResource):
        signature = inspect.signature(cls.remove, eval_str=True)

        assert list(signature.parameters) == ["self", "name", "sounds"]
        assert signature.parameters["sounds"].kind is inspect.Parameter.KEYWORD_ONLY
        assert signature.parameters["sounds"].default is True
        assert signature.return_annotation is None
    assert inspect.iscoroutinefunction(AsyncScriptsResource.remove)
    assert not inspect.iscoroutinefunction(ScriptsResource.remove)


def test_the_docstring_says_that_the_sounds_go_by_default() -> None:
    for cls in (ScriptsResource, AsyncScriptsResource):
        doc = inspect.getdoc(cls.remove) or ""

        assert "removed by default" in doc
        assert "apps.delete" in doc
        assert "sounds=False" in doc


async def test_the_app_is_deleted_and_then_its_sounds(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _remove(clock)

    assert result is None
    assert handler.sent == [("DELETE", _APP), ("DELETE", _SOUNDS)]
    for request in handler.requests:
        assert request.read() == b""
        assert request.headers["Authorization"].startswith("Basic ")


async def test_no_capabilities_are_read(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _remove(clock)

    assert len(handler.requests) == 2


async def test_without_the_sounds_one_request_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _remove(clock, sounds=False)

    assert handler.sent == [("DELETE", _APP)]


async def test_an_error_of_the_first_request_sends_no_second(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(403, "forbidden", "setup mode"))
    clock = connect(handler)

    with pytest.raises(ForbiddenError):
        await _remove(clock)

    assert handler.sent == [("DELETE", _APP)]


async def test_an_error_of_the_second_request_is_raised_as_it_is(
    connect: Connect,
) -> None:
    handler = _Clock(ok_answer(), _refused(404, "notFound", "no such MP3"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _remove(clock)

    assert type(caught.value) is NotFoundError
    assert caught.value.message == "no such MP3"
    assert caught.value.__cause__ is None
    assert handler.sent == [("DELETE", _APP), ("DELETE", _SOUNDS)]


async def test_a_repeat_after_an_error_of_the_second_request_sends_both_again(
    connect: Connect,
) -> None:
    handler = _Clock(
        ok_answer(), _refused(403, "forbidden", "setup mode"), ok_answer(), ok_answer()
    )
    clock = connect(handler)

    with pytest.raises(ForbiddenError):
        await _remove(clock)
    await _remove(clock)

    assert handler.sent == [("DELETE", _APP), ("DELETE", _SOUNDS)] * 2


async def test_nothing_is_looked_at_before_and_no_404_is_caught(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(404, "notFound", "no such script"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _remove(clock)

    assert handler.sent == [("DELETE", _APP)]


async def test_a_busy_clock_is_asked_again_for_each_request(
    connect: Connect,
) -> None:
    handler = _Clock(
        error_answer(503, "serviceBusy"),
        ok_answer(),
        error_answer(503, "serviceBusy"),
        ok_answer(),
    )
    clock = connect(handler)

    await _remove(clock)

    assert handler.sent == [("DELETE", _APP)] * 2 + [("DELETE", _SOUNDS)] * 2


async def test_a_request_that_times_out_is_not_sent_again(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _remove(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize("sounds", [None, 0, 1, "yes", "", [], 1.0])
async def test_a_sounds_that_is_no_bool_sends_nothing(
    connect: Connect, sounds: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="sounds must be a bool") as caught:
        await _remove(clock, sounds=sounds)

    assert type(caught.value) is ValueError
    assert handler.requests == []


@pytest.mark.parametrize(
    "name",
    ["", "a b", "a/b", "..", "a.b", "ä", "a" * 33, "active", "order", _SECRET, None, 5],
)
@pytest.mark.parametrize("sounds", [True, False])
async def test_a_name_that_is_refused_sends_nothing(
    connect: Connect, name: Any, sounds: bool
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name") as caught:
        await _remove(clock, name, sounds=sounds)

    assert type(caught.value) is ValueError
    assert "SECRET" not in str(caught.value)
    assert "7731" not in str(caught.value)
    assert handler.requests == []


async def test_the_sounds_are_a_keyword_only_argument(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(TypeError):
        await resolve(clock.client.scripts.remove("clock", False))  # type: ignore[call-arg]
