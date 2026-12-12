"""Tests for ``scripts.update`` of both clients, with the capabilities of the clock."""

import logging
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    RequestTimeout,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_PATH = "/api/v1/apps/script-update/clock"
_SECRET = "SECRET-VALUE-7731"
_SOURCE = "# new\nclass Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
_EXPECTED = "# old\nclass Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
# A clock that does not report the flag, and one that reports it as false.
_NO_FLAG = {k: v for k, v in LINUX_CAPABILITIES.items() if k != "scriptUpdates"}
_FLAG_OFF = {**LINUX_CAPABILITIES, "scriptUpdates": False}
_FLAG_NOT_TRUE = [
    pytest.param(_NO_FLAG, id="missing"),
    pytest.param(_FLAG_OFF, id="false"),
]


class _Clock:
    """A handler that answers the capabilities and the update.

    The capabilities are read in turn and the last one stays. Every other request
    is answered in turn too, and the last answer stays. All requests are kept.
    """

    def __init__(
        self,
        *answers: httpx.Response,
        capabilities: tuple[dict[str, Any], ...] = (LINUX_CAPABILITIES,),
    ) -> None:
        self.capabilities = list(capabilities)
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            current = self.capabilities
            return httpx.Response(
                200, json=current.pop(0) if len(current) > 1 else current[0]
            )
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def updates(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != _CAPABILITIES]


def _refused(status: int, code: str, message: str = "reason") -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


async def _update(
    clock: Driver,
    name: Any = "clock",
    source: Any = _SOURCE,
    expected_source: Any = _EXPECTED,
) -> object:
    return await resolve(
        clock.client.scripts.update(name, source, expected_source=expected_source)
    )


# What is sent.


async def test_an_update_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    assert await _update(clock, "clock", "-- ä\r\n", "-- a\n") is None

    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.updates
    assert request.method == "PUT"
    assert request.url.raw_path == _PATH.encode()
    assert (
        request.read() == '{"expected_source":"-- a\\n","source":"-- ä\\r\\n"}'.encode()
    )
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_a_script_to_be_created_sends_null(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock, "clock", "b", None)

    (request,) = handler.updates
    assert request.read() == b'{"expected_source":null,"source":"b"}'


async def test_the_answer_is_none(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"ok": True, "added": 1})))

    assert await _update(clock) is None


@pytest.mark.parametrize(
    "content", [b"{}", b'{"ok":false}', b"", b"[]", b"class A\nend", b'{"ok":true}x']
)
async def test_an_answer_that_is_not_ok_is_invalid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _update(clock)


async def test_a_body_of_several_mebibytes_is_sent(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    size = 3 * 1024 * 1024

    await _update(clock, "clock", "-" * size, "+" * size)

    (request,) = handler.updates
    assert len(request.read()) == 2 * size + len(b'{"expected_source":"","source":""}')


async def test_a_source_that_was_read_is_sent_back_as_it_was(
    connect: Connect,
) -> None:
    source = "﻿# ä \U0001f600\r\nlone\rcr\ttab\x00nul"
    handler = _Clock(httpx.Response(200, content=source.encode()), ok_answer())
    clock = connect(handler)

    read = await resolve(clock.client.scripts.source("clock"))
    await _update(clock, "clock", _SOURCE, read)

    assert read == source
    request = handler.updates[-1]
    assert (
        request.read()
        == (
            '{"expected_source":"﻿# ä \U0001f600\\r\\nlone\\rcr\\ttab\\u0000nul",'
            f'"source":"{_SOURCE.replace(chr(10), chr(92) + "n")}"}}'
        ).encode()
    )


# What is refused before anything is sent.


@pytest.mark.parametrize(
    "name",
    [
        *("active", "next", "previous", "order"),
        *("", ".", "..", "a/b", "a b", "ä", "a" * 33, "a\ud800"),
        *(None, 1, b"a", ["a"]),
    ],
)
async def test_a_refused_name_sends_nothing(connect: Connect, name: Any) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _update(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("value", [None, 1, b"a", ["a"], "a\ud800"])
async def test_a_source_that_is_no_text_sends_nothing(
    connect: Connect, value: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _update(clock, source=value)

    assert handler.requests == []


@pytest.mark.parametrize("value", [1, b"a", ["a"], "a\ud800", False])
async def test_an_expected_source_that_is_no_text_sends_nothing(
    connect: Connect, value: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _update(clock, expected_source=value)

    assert handler.requests == []


async def test_a_missing_expected_source_sends_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError, match="expected_source"):
        await resolve(clock.client.scripts.update("clock", _SOURCE))  # type: ignore[call-arg]

    assert handler.requests == []


async def test_a_refusal_never_shows_the_name_or_a_text(connect: Connect) -> None:
    clock = connect(_Clock())

    for name, source, expected in (
        (_SECRET + "/x", _SOURCE, None),
        (_SECRET + "\ud800", _SOURCE, None),
        ("clock", _SECRET + "\ud800", None),
        ("clock", _SOURCE, _SECRET + "\ud800"),
    ):
        with pytest.raises(ValueError, match=r".") as caught:
            await _update(clock, name, source, expected)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


# The answers of the clock.


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (409, "scriptChanged", ConflictError),
        (409, "scriptsOnHost", ConflictError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_an_error_answer_raises_its_exception_and_is_not_sent_again(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code, "reason"))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _update(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.updates) == 1
    assert clock.sleeps == []


async def test_a_changed_source_is_a_conflict_with_its_code(connect: Connect) -> None:
    clock = connect(_Clock(_refused(409, "scriptChanged", "script changed")))

    with pytest.raises(ConflictError) as caught:
        await _update(clock)

    assert type(caught.value) is ConflictError
    assert caught.value.code == "scriptChanged"
    assert caught.value.message == "script changed"


async def test_a_rolled_back_update_is_an_invalid_value(connect: Connect) -> None:
    message = "syntax_error: expected ')' before 'end'; old version restored"
    clock = connect(_Clock(_refused(422, "validationFailed", message)))

    with pytest.raises(InvalidValueError) as caught:
        await _update(clock)

    assert caught.value.message == message
    assert caught.value.field is None


async def test_a_busy_clock_gets_the_identical_bytes_again(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(retried)

    await _update(clock, "clock", "-- ä\r\nreturn nil", "-- ö")

    first, second = retried.updates
    assert first.read() == second.read()
    assert first.read() == (
        '{"expected_source":"-- ö","source":"-- ä\\r\\nreturn nil"}'.encode()
    )
    assert (first.method, first.url, dict(first.headers)) == (
        second.method,
        second.url,
        dict(second.headers),
    )
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _update(other)
    assert len(busy.updates) == 3


async def test_a_request_that_times_out_is_never_sent_again(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _update(clock)

    assert [r.url.path for r in requests] == [_CAPABILITIES, _PATH]
    assert clock.sleeps == []


async def test_an_update_uses_the_normal_timeout_of_the_client(
    connect: Connect,
) -> None:
    seen: list[dict[str, float | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        seen.append(dict(request.extensions["timeout"]))
        return ok_answer()

    clock = connect(handler, timeout=7.0, upload_timeout=99.0)

    await _update(clock)

    assert set(seen[0].values()) == {7.0}


async def test_a_repeated_call_after_the_first_one_won_is_a_conflict(
    connect: Connect,
) -> None:
    handler = _Clock(ok_answer(), _refused(409, "scriptChanged", "script changed"))
    clock = connect(handler)

    await _update(clock)
    with pytest.raises(ConflictError):
        await _update(clock)

    assert len(handler.updates) == 2


# The capability.


@pytest.mark.parametrize("capabilities", _FLAG_NOT_TRUE)
async def test_a_clock_without_the_flag_is_refused_before_any_write(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=(capabilities,))
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await _update(clock)

    assert handler.paths == [_CAPABILITIES]
    assert (caught.value.feature, caught.value.platform) == (
        "the conditional update of a script",
        "linux",
    )
    assert (
        str(caught.value)
        == "the conditional update of a script is not supported on platform linux"
    )


async def test_the_update_is_never_replaced_by_an_install(connect: Connect) -> None:
    handler = _Clock(capabilities=(_NO_FLAG,))
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _update(clock)

    assert all("/api/v1/apps/script/" not in path for path in handler.paths)
    assert handler.updates == []


async def test_a_clock_of_another_platform_with_the_flag_is_sent_to(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=({**ESP32_CAPABILITIES, "scriptUpdates": True},))
    clock = connect(handler)

    await _update(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_the_flag_in_the_cache_costs_no_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _update(clock)
    await _update(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_a_missing_flag_in_the_cache_is_read_once_more(connect: Connect) -> None:
    handler = _Clock(capabilities=(_NO_FLAG, LINUX_CAPABILITIES))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await _update(clock)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, _PATH]


async def test_stale_capabilities_are_read_once_and_then_refused(
    connect: Connect,
) -> None:
    handler = _Clock(capabilities=(_NO_FLAG,))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(UnsupportedFeatureError):
        await _update(clock)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES]


async def test_a_404_with_the_flag_still_set_is_not_found(connect: Connect) -> None:
    handler = _Clock(error_answer(404, "notFound"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _update(clock)

    # The flag is read again, to tell a missing script from a missing route.
    assert handler.paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


async def test_a_404_after_the_flag_is_gone_is_an_unsupported_feature(
    connect: Connect,
) -> None:
    handler = _Clock(
        error_answer(404, "notFound"), capabilities=(LINUX_CAPABILITIES, _NO_FLAG)
    )
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _update(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


async def test_a_404_is_not_found_if_the_capabilities_cannot_be_read(
    connect: Connect,
) -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            if requests.count(_CAPABILITIES) == 1:
                return httpx.Response(200, json=LINUX_CAPABILITIES)
            return error_answer(500, "internalError")
        return error_answer(404, "notFound")

    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await _update(clock)


async def test_a_conflict_does_not_read_the_capabilities_again(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(409, "scriptChanged"))
    clock = connect(handler)

    with pytest.raises(ConflictError):
        await _update(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


# What is logged.


async def test_the_debug_log_holds_neither_the_texts_nor_the_answer(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(_refused(422, "validationFailed", _SECRET)))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    with pytest.raises(InvalidValueError):
        await _update(clock, "clock", f"-- {_SECRET}\n", f"-- {_SECRET}\n")

    own = [r.getMessage() for r in caplog.records if r.name == "awtrixng"]
    assert "PUT /api/v1/apps/script-update/clock answered 422" in own
    assert _SECRET not in caplog.text
