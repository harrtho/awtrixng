"""Tests that both clients check the size of a body before they send it."""

import traceback
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import (
    ConnectionFailed,
    PayloadTooLargeError,
    RequestTimeout,
    UnsupportedFeatureError,
)
from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    RawContent,
    Requirement,
    encode_json,
    parse_ok,
)
from awtrixng._requests.limits import LARGE_LIMIT, SMALL_LIMIT
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.bodies import json_body, text_size
from tests.clients import Connect, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_PATH = "/body"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
_SMALL_PLATFORMS = [ESP32_CAPABILITIES, _ESP32S3]
_LARGE_PLATFORMS = [TC002_CAPABILITIES, LINUX_CAPABILITIES, _NEWER]
_SECRET = "hunter2"


def _operation(body: object, **options: Any) -> Operation[None]:
    return Operation(
        method="POST", path=_PATH, json_body=body, parse=parse_ok, **options
    )


class _Clock:
    """A handler that answers the capabilities with a fixed answer.

    Everything else succeeds. The paths and the bodies of all requests are kept.
    """

    def __init__(self, capabilities: dict[str, Any] | None = None) -> None:
        self.capabilities = capabilities if capabilities is not None else {}
        self.paths: list[str] = []
        self.bodies: list[bytes] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        self.bodies.append(request.content)
        return ok_answer()


@pytest.mark.parametrize("size", [0, 100, SMALL_LIMIT - 1, SMALL_LIMIT])
async def test_small_body_is_sent_without_capabilities(
    connect: Connect, size: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await clock.send(_operation(json_body(max(size, 8))))

    assert handler.paths == [_PATH]


@pytest.mark.parametrize(
    "capabilities", _LARGE_PLATFORMS, ids=["tc002", "linux", "unknown"]
)
@pytest.mark.parametrize("size", [SMALL_LIMIT + 1, LARGE_LIMIT - 1, LARGE_LIMIT])
async def test_larger_body_is_sent_to_platforms_that_take_it(
    connect: Connect, capabilities: dict[str, Any], size: int
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    await clock.send(_operation(json_body(size)))

    assert handler.paths == [_CAPABILITIES, _PATH]
    assert len(handler.bodies[0]) == size


@pytest.mark.parametrize("capabilities", _SMALL_PLATFORMS, ids=["esp32", "esp32s3"])
@pytest.mark.parametrize("size", [SMALL_LIMIT + 1, LARGE_LIMIT])
async def test_larger_body_is_refused_by_small_platforms(
    connect: Connect, capabilities: dict[str, Any], size: int
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(json_body(size)))

    assert handler.paths == [_CAPABILITIES]
    assert error.value.status == 413
    assert error.value.code == "payloadTooLarge"
    assert f"{size} bytes" in str(error.value)
    assert "platform " + capabilities["platform"]["id"] in str(error.value)


@pytest.mark.parametrize(
    "capabilities",
    [*_SMALL_PLATFORMS, TC002_CAPABILITIES, _NEWER],
    ids=["esp32", "esp32s3", "tc002", "unknown"],
)
@pytest.mark.parametrize("size", [LARGE_LIMIT + 1, 3 * 1024 * 1024])
async def test_body_above_two_mebibytes_is_refused_except_for_linux(
    connect: Connect, capabilities: dict[str, Any], size: int
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(json_body(size)))

    assert handler.paths == [_CAPABILITIES]
    assert f"{size} bytes" in str(error.value)
    assert "it was not sent" in str(error.value)


@pytest.mark.parametrize("size", [LARGE_LIMIT + 1, 3 * 1024 * 1024])
async def test_body_above_two_mebibytes_is_sent_to_linux(
    connect: Connect, size: int
) -> None:
    handler = _Clock(LINUX_CAPABILITIES)
    clock = connect(handler)

    await clock.send(_operation(json_body(size)))

    assert handler.paths == [_CAPABILITIES, _PATH]
    assert len(handler.bodies[0]) == size


_EIGHT_MEBIBYTES = 8 * 1024 * 1024


class _LinuxClock(_Clock):
    """A clock of the platform linux that answers 413 for more than 8 MiB."""

    def __init__(self) -> None:
        super().__init__(LINUX_CAPABILITIES)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        answer = super().__call__(request)
        if len(request.content) > _EIGHT_MEBIBYTES:
            return error_answer(413, "payloadTooLarge")
        return answer


async def test_body_of_eight_mebibytes_is_sent_to_linux(connect: Connect) -> None:
    handler = _LinuxClock()
    clock = connect(handler)

    await clock.send(_operation(json_body(_EIGHT_MEBIBYTES)))

    assert handler.paths == [_CAPABILITIES, _PATH]
    assert len(handler.bodies[0]) == _EIGHT_MEBIBYTES


async def test_body_of_sixteen_mebibytes_is_sent_to_linux_which_refuses_it(
    connect: Connect,
) -> None:
    handler = _LinuxClock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(json_body(2 * _EIGHT_MEBIBYTES)))

    # The body was sent, so the answer is the one of the clock.
    assert handler.paths == [_CAPABILITIES, _PATH]
    assert "it was not sent" not in str(error.value)


async def test_body_above_two_mebibytes_asks_for_the_platform_once(
    connect: Connect,
) -> None:
    handler = _Clock(LINUX_CAPABILITIES)
    clock = connect(handler)

    await clock.send(_operation(json_body(LARGE_LIMIT + 1)))
    await clock.send(_operation(json_body(LARGE_LIMIT + 2)))

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@pytest.mark.parametrize(
    "answer",
    [
        lambda: error_answer(500, "internalError"),
        lambda: httpx.Response(200, json={"platform": "wrong"}),
    ],
    ids=["500", "shape"],
)
async def test_body_above_two_mebibytes_is_refused_if_the_platform_is_unknown(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return answer() if request.url.path == _CAPABILITIES else ok_answer()

    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(json_body(LARGE_LIMIT + 1)))

    assert paths == [_CAPABILITIES]
    assert "that this client sends" in str(error.value)


@pytest.mark.parametrize(
    "answer",
    [
        lambda: error_answer(500, "internalError"),
        lambda: httpx.Response(200, json={"platform": "wrong"}),
    ],
    ids=["500", "shape"],
)
async def test_body_of_two_mebibytes_is_sent_if_the_platform_is_unknown(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return answer() if request.url.path == _CAPABILITIES else ok_answer()

    clock = connect(handler)

    await clock.send(_operation(json_body(LARGE_LIMIT)))
    with pytest.raises(PayloadTooLargeError):
        await clock.send(_operation(json_body(LARGE_LIMIT + 1)))

    assert paths == [_CAPABILITIES, _PATH, _CAPABILITIES]


# Each case has a platform that takes the limit itself, so that a body of that size
# is sent, and one byte more is not.
_BOUNDARIES = [(SMALL_LIMIT, ESP32_CAPABILITIES), (LARGE_LIMIT, TC002_CAPABILITIES)]


@pytest.mark.parametrize("filler", ["é", "€", "😀"])
@pytest.mark.parametrize(("limit", "capabilities"), _BOUNDARIES, ids=["8192", "2MiB"])
async def test_bytes_are_counted_and_not_characters(
    connect: Connect, filler: str, limit: int, capabilities: dict[str, Any]
) -> None:
    clock = connect(_Clock(capabilities))
    body = json_body(limit + 1, filler)
    # Characters would be below the limit, but bytes are above it.
    assert len(encode_json(body).decode()) < limit

    with pytest.raises(PayloadTooLargeError):
        await clock.send(_operation(body))
    await clock.send(_operation(json_body(limit, filler)))


# Written with more bytes than characters, so that the size depends on how the
# body is written.
@pytest.mark.parametrize("filler", ['"', "\\", "\x01", "\n"])
@pytest.mark.parametrize(("limit", "capabilities"), _BOUNDARIES, ids=["8192", "2MiB"])
async def test_escaped_characters_are_counted_as_written(
    connect: Connect, filler: str, limit: int, capabilities: dict[str, Any]
) -> None:
    clock = connect(_Clock(capabilities))

    with pytest.raises(PayloadTooLargeError):
        await clock.send(_operation(json_body(limit + 1, filler)))
    await clock.send(_operation(json_body(limit, filler)))


@pytest.mark.parametrize(
    ("filler", "bytes_per_filler"),
    [("é", 2), ("€", 3), ("😀", 4), ('"', 2), ("\\", 2), ("\n", 2), ("\x01", 6)],
)
def test_bytes_of_a_text_inside_a_body(filler: str, bytes_per_filler: int) -> None:
    # Pins how a body is written, as the limits are counted on what is written.
    assert text_size(filler) == bytes_per_filler


async def test_cached_capabilities_are_used(connect: Connect) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await resolve(clock.client.device.capabilities())
    with pytest.raises(PayloadTooLargeError):
        await clock.send(_operation(json_body(SMALL_LIMIT + 1)))

    assert handler.paths == [_CAPABILITIES]


async def test_capabilities_are_read_once(connect: Connect) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)

    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))
    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_capabilities_are_read_once_for_a_platform_that_is_not_known(
    connect: Connect,
) -> None:
    handler = _Clock(_NEWER)
    clock = connect(handler)

    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))
    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


async def test_capabilities_read_for_a_requirement_are_used(connect: Connect) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)
    guarded = Operation(
        method="POST",
        path=_PATH,
        json_body=json_body(SMALL_LIMIT + 1),
        parse=parse_ok,
        requires=Requirement("a feature", frozenset({"tc002"})),
    )

    await clock.send(guarded)

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_capabilities_are_read_again_after_they_were_dropped(
    connect: Connect,
) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)
    change = Operation(
        method="POST", path="/change", parse=parse_ok, drops_capabilities=True
    )
    large = _operation(json_body(SMALL_LIMIT + 1))

    await clock.send(large)
    await clock.send(change)
    await clock.send(large)

    assert handler.paths == [_CAPABILITIES, _PATH, "/change", _CAPABILITIES, _PATH]


@pytest.mark.parametrize(
    "answer",
    [
        lambda: error_answer(401, "unauthorized"),
        lambda: error_answer(403, "forbidden"),
        lambda: error_answer(500, "internalError"),
        lambda: httpx.Response(200, content=b"not JSON"),
        lambda: httpx.Response(200, json={"platform": "wrong"}),
    ],
    ids=["401", "403", "500", "text", "shape"],
)
async def test_body_is_sent_if_capabilities_answer_with_an_error(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return answer() if request.url.path == _CAPABILITIES else ok_answer()

    clock = connect(handler)

    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))
    await clock.send(_operation(json_body(SMALL_LIMIT + 1)))

    # Nothing was cached, so the second body asks again.
    assert paths == [_CAPABILITIES, _PATH, _CAPABILITIES, _PATH]


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError("refused"), ConnectionFailed),
        (httpx.ReadTimeout("slow"), RequestTimeout),
    ],
    ids=["connection", "timeout"],
)
@pytest.mark.parametrize("size", [SMALL_LIMIT + 1, LARGE_LIMIT + 1])
async def test_failure_to_read_capabilities_is_raised(
    connect: Connect,
    failure: httpx.RequestError,
    expected: type[Exception],
    size: int,
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        raise failure

    clock = connect(handler)

    with pytest.raises(expected):
        await clock.send(_operation(json_body(size)))

    assert paths == [_CAPABILITIES]


async def test_policy_none_sends_any_body(connect: Connect) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await clock.send(_operation(json_body(3 * 1024 * 1024), body_limit=BodyLimit.NONE))

    assert handler.paths == [_PATH]


@pytest.mark.parametrize("capabilities", [ESP32_CAPABILITIES, TC002_CAPABILITIES])
async def test_fixed_limit_is_the_same_for_every_platform(
    connect: Connect, capabilities: dict[str, Any]
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    await clock.send(_operation(json_body(16384), body_limit=16384))
    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(json_body(16385), body_limit=16384))

    assert handler.paths == [_PATH]
    assert "the 16384 bytes that this request takes" in str(error.value)


async def test_fixed_limit_below_the_small_limit_is_checked(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await clock.send(_operation(json_body(1025), body_limit=1024))

    assert handler.paths == []


async def test_raw_body_is_checked_by_its_policy(connect: Connect) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)
    data = b"x" * (SMALL_LIMIT + 1)

    def raw(**options: Any) -> Operation[None]:
        content = RawContent(data, "text/plain")
        return Operation(
            method="PUT", path=_PATH, content=content, parse=parse_ok, **options
        )

    with pytest.raises(PayloadTooLargeError):
        await clock.send(raw())
    await clock.send(raw(body_limit=BodyLimit.NONE))

    assert handler.paths == [_CAPABILITIES, _PATH]


async def test_request_without_a_body_is_not_checked(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await clock.send(Operation(method="GET", path=_PATH, parse=parse_ok, query={}))

    assert handler.paths == [_PATH]


async def test_refused_body_does_not_show_in_the_error(connect: Connect) -> None:
    clock = connect(_Clock(ESP32_CAPABILITIES))
    body = {"password": _SECRET, "t": json_body(SMALL_LIMIT + 1)["t"]}

    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_operation(body))

    shown = "".join(traceback.format_exception(error.value))
    for text in (str(error.value), repr(error.value), shown):
        assert _SECRET not in text
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


async def test_requirement_is_checked_before_the_size(connect: Connect) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)
    guarded = Operation(
        method="POST",
        path=_PATH,
        json_body=json_body(SMALL_LIMIT + 1),
        parse=parse_ok,
        requires=Requirement("a feature", frozenset({"tc002"})),
    )

    with pytest.raises(UnsupportedFeatureError):
        await clock.send(guarded)

    assert handler.paths == [_CAPABILITIES]


async def test_body_that_cannot_be_written_is_refused_before_any_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="cannot be written as JSON"):
        await clock.send(_operation(object()))

    assert handler.paths == []


async def test_busy_clock_gets_the_same_body_again(connect: Connect) -> None:
    paths: list[str] = []
    bodies: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=TC002_CAPABILITIES)
        bodies.append(request.content)
        if len(bodies) == 1:
            return error_answer(503, "serviceBusy", {"Retry-After": "2"})
        return ok_answer()

    clock = connect(handler)

    await clock.send(_operation(json_body(9000)))

    assert paths == [_CAPABILITIES, _PATH, _PATH]
    assert bodies[0] == bodies[1]
    assert len(bodies[0]) == 9000
    assert clock.sleeps == [2.0]


def _upload(size: int, **options: Any) -> Operation[None]:
    files = (FilePart("file", "ding.mp3", b"x" * size, "audio/mpeg"),)
    return Operation(method="POST", path=_PATH, files=files, parse=parse_ok, **options)


async def test_multipart_body_without_a_limit_never_reads_capabilities(
    connect: Connect,
) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await clock.send(_upload(3 * 1024 * 1024, body_limit=BodyLimit.NONE))

    assert handler.paths == [_PATH]
    assert len(handler.bodies[0]) > 3 * 1024 * 1024


async def test_a_limit_counts_the_framing_of_a_multipart_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    await clock.send(_upload(100, body_limit=BodyLimit.NONE))
    whole = len(handler.bodies[0])
    assert whole > 100

    await clock.send(_upload(100, body_limit=whole))
    with pytest.raises(PayloadTooLargeError) as error:
        await clock.send(_upload(100, body_limit=whole - 1))

    assert len(handler.bodies) == 2
    assert f"the request body has {whole} bytes" in str(error.value)


async def test_a_busy_clock_gets_the_same_multipart_body_again(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return error_answer(503, "serviceBusy", {"Retry-After": "2"})
        return ok_answer()

    clock = connect(handler)

    await clock.send(_upload(50, body_limit=BodyLimit.NONE))

    assert len(requests) == 2
    assert requests[0].content == requests[1].content
    assert requests[0].headers["Content-Type"] == requests[1].headers["Content-Type"]
    assert (
        requests[0].headers["Content-Type"].startswith("multipart/form-data; boundary=")
    )
