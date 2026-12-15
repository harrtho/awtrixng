"""Tests for setting the switched-off apps and the order of the apps."""

import base64
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    UnavailableError,
)
from awtrixng._requests.apps import set_app_order
from awtrixng._requests.limits import LARGE_LIMIT, SMALL_LIMIT
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_ORDER = b"/api/v1/apps/order"
_CAPABILITIES = b"/api/v1/capabilities"
# What is neither a list nor a tuple: a text would be read letter by letter, and
# the others have no order, or are used up by a look.
_NO_SEQUENCES: list[object] = [
    "ab",
    "",
    b"ab",
    bytearray(b"ab"),
    {"a"},
    frozenset({"a"}),
    {"a": 1},
    1,
    1.5,
    True,
    range(2),
    (name for name in "ab"),
    iter(["a"]),
    map(str, [1]),
]
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
# Built-in names are valid, as are all that an app can have.
_VALID_NAMES = ["a", "Time", "Date", "a_b-c", "0", "grp0", "x" * 32, "Active", "ORDER"]
# The clock took all of them in its lists, except the empty text, but the
# library sends no name that it would refuse in a path.
_INVALID_NAMES = [
    "",
    "a b",
    "a.b",
    "a/b",
    "a%20b",
    "ä",
    "x" * 33,
    "active",
    "next",
    "previous",
    "order",
]
_SECRET = "secret value"


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class _CapableClock(_Clock):
    """A clock that tells its capabilities, and answers all else with success."""

    def __init__(self, capabilities: dict[str, Any]) -> None:
        super().__init__()
        self.capabilities = capabilities

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/capabilities":
            self.requests.append(request)
            return httpx.Response(200, json=self.capabilities)
        return super().__call__(request)


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


async def _set(clock: Driver, *args: Any, **kwargs: Any) -> None:
    await resolve(clock.client.apps.set_order(*args, **kwargs))


async def _set_one(clock: Driver) -> None:
    await _set(clock, ["a"], ["b"])


def _body_of_size(size: int) -> list[str]:
    """Return the order whose body, with an empty ``disabled``, has this size."""
    # The body is 25 bytes and, for each name, the length of the name and 3 for
    # its quotes and a comma. Names of 29 characters leave a last name of 1 to
    # 32 characters.
    names = ["a" * 29] * ((size - 29) // 32)
    names.append("a" * (size - 25 - 32 * len(names) - 3))
    return names


async def test_an_order_is_set_with_a_put_and_a_body(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.set_order(["a"], ["b"])  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == _ORDER
    assert request.url.query == b""
    assert request.read() == b'{"disabled":["a"],"order":["b"]}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    ("args", "kwargs", "body"),
    [
        (([], []), {}, b'{"disabled":[],"order":[]}'),
        (([],), {}, b'{"disabled":[]}'),
        (([],), {"order": None}, b'{"disabled":[]}'),
        (([],), {"order": []}, b'{"disabled":[],"order":[]}'),
        ((["a", "b"],), {}, b'{"disabled":["a","b"]}'),
        (
            (),
            {"disabled": ["a"], "order": ["b", "c"]},
            b'{"disabled":["a"],"order":["b","c"]}',
        ),
        ((("a", "b"), ("c", "d")), {}, b'{"disabled":["a","b"],"order":["c","d"]}'),
        (([], ["a", "a", "b"]), {}, b'{"disabled":[],"order":["a","a","b"]}'),
        ((["a", "a"], []), {}, b'{"disabled":["a","a"],"order":[]}'),
        ((["a"], ["a"]), {}, b'{"disabled":["a"],"order":["a"]}'),
    ],
)
async def test_the_body_holds_the_lists_as_they_are_given(
    connect: Connect, args: tuple[Any, ...], kwargs: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, *args, **kwargs)

    (request,) = handler.requests
    assert request.read() == body


async def test_the_lists_are_kept_in_their_order(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, ["c", "a", "b"], ["z", "y", "x"])

    assert (
        handler.requests[0].read()
        == b'{"disabled":["c","a","b"],"order":["z","y","x"]}'
    )


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_sent_in_either_list(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, [name], [name])

    assert handler.requests[0].read() == b'{"disabled":["%b"],"order":["%b"]}' % (
        name.encode(),
        name.encode(),
    )


async def test_the_lists_that_were_given_are_not_changed(connect: Connect) -> None:
    clock = connect(_Clock())
    disabled = ["b", "a", "b"]
    order = ["c", "c"]

    await _set(clock, disabled, order)

    assert (disabled, order) == (["b", "a", "b"], ["c", "c"])


def test_the_body_is_made_when_the_builder_is_called() -> None:
    disabled = ["a"]
    order = ["b"]

    operation = set_app_order(disabled, order)
    disabled.append("c")
    order.clear()

    assert operation.json_body == {"disabled": ["a"], "order": ["b"]}


async def test_the_body_is_made_when_the_call_is_made(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    order = ["a"]

    await _set(clock, [], order)
    order.append("b")
    await _set(clock, [], order)

    assert [request.read() for request in handler.requests] == [
        b'{"disabled":[],"order":["a"]}',
        b'{"disabled":[],"order":["a","b"]}',
    ]


@pytest.mark.parametrize("value", _NO_SEQUENCES)
async def test_a_disabled_that_is_no_list_is_refused(
    connect: Connect, value: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="disabled must be a list or a tuple"):
        await _set(clock, value)

    assert handler.requests == []


async def test_a_disabled_of_none_is_refused(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="disabled must be a list or a tuple"):
        await _set(clock, None, ["a"])

    assert handler.requests == []


@pytest.mark.parametrize("value", _NO_SEQUENCES)
async def test_an_order_that_is_no_list_is_refused(
    connect: Connect, value: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="order must be a list or a tuple"):
        await _set(clock, [], value)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_an_element_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"disabled\[1\] must be a str"):
        await _set(clock, ["a", name])
    with pytest.raises(ValueError, match=r"order\[1\] must be a str"):
        await _set(clock, [], ["a", name])

    assert handler.requests == []


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_is_not_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"disabled\[2\]"):
        await _set(clock, ["a", "b", name])
    with pytest.raises(ValueError, match=r"order\[0\]"):
        await _set(clock, [], [name, "b"])

    assert handler.requests == []


@pytest.mark.parametrize("bad", [f"{_SECRET}!", 17, b"b", _SECRET.encode()])
async def test_a_message_does_not_hold_what_was_given(
    connect: Connect, bad: object
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match=r"disabled\[1\]") as caught:
        await _set(clock, ["a", bad])
    assert _SECRET not in str(caught.value)
    assert "17" not in str(caught.value)
    with pytest.raises(ValueError, match=r"order\[1\]") as caught:
        await _set(clock, [], ["a", bad])
    assert _SECRET not in str(caught.value)
    assert "17" not in str(caught.value)


async def test_the_message_of_a_refused_name_does_not_depend_on_the_name(
    connect: Connect,
) -> None:
    clock = connect(_Clock())
    messages = set()

    # A reserved word is among them: it is not repeated, as the others are not.
    for name in ["order", "previous", "bad name", "x" * 33, _SECRET]:
        with pytest.raises(ValueError, match=r"^disabled\[0\]") as caught:
            await _set(clock, [name])
        messages.add(str(caught.value))
        with pytest.raises(ValueError, match=r"^order\[0\]") as caught:
            await _set(clock, [], [name])
        messages.add(str(caught.value).replace("order[0]", "disabled[0]", 1))

    assert len(messages) == 1


@pytest.mark.parametrize("value", [_SECRET, _SECRET.encode(), {_SECRET}])
async def test_a_message_for_a_wrong_type_does_not_hold_the_value(
    connect: Connect, value: object
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="disabled must be") as caught:
        await _set(clock, value)
    assert _SECRET not in str(caught.value)
    with pytest.raises(ValueError, match="order must be") as caught:
        await _set(clock, [], value)
    assert _SECRET not in str(caught.value)


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ((5, 5), "disabled must be"),
        ((None, 5), "disabled must be"),
        (([1], 5), r"disabled\[0\] must be a str"),
        ((["active"], 5), r"disabled\[0\]"),
        ((["a"], 5), "order must be"),
        ((["a"], [1]), r"order\[0\] must be a str"),
        ((["a"], ["order"]), r"order\[0\]"),
    ],
)
async def test_the_arguments_are_checked_in_order(
    connect: Connect, args: tuple[object, ...], message: str
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=message):
        await _set(clock, *args)

    assert handler.requests == []


def test_a_subclass_of_list_and_of_str_is_taken() -> None:
    class _Names(list[str]):
        pass

    class _Name(str):
        pass

    operation = set_app_order(_Names([_Name("a")]), (_Name("b"),))

    assert operation.json_body == {"disabled": ["a"], "order": ["b"]}


async def test_the_same_requests_are_sent_by_both_clients(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, ["a"])
    await _set(clock, ["a"], [])
    await _set(clock, ("a",), ("b",))

    assert [
        (request.method, request.url.raw_path, request.read())
        for request in handler.requests
    ] == [
        ("PUT", _ORDER, b'{"disabled":["a"]}'),
        ("PUT", _ORDER, b'{"disabled":["a"],"order":[]}'),
        ("PUT", _ORDER, b'{"disabled":["a"],"order":["b"]}'),
    ]


def test_the_builder_makes_a_plain_operation() -> None:
    operation = set_app_order(["a"], ["b"])
    short = set_app_order([])

    assert (operation.method, operation.path) == ("PUT", "/api/v1/apps/order")
    assert operation.json_body == {"disabled": ["a"], "order": ["b"]}
    assert operation.requires is None
    assert short.json_body == {"disabled": []}
    assert "order" not in short.json_body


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
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _set_one(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [("PUT", _ORDER)]


def _not_saved() -> httpx.Response:
    body = {
        "error": {"code": "insufficientStorage", "message": "applied, not saved yet"}
    }
    return httpx.Response(507, json=body)


async def test_a_change_that_is_not_saved_is_told_apart(connect: Connect) -> None:
    handler = _Clock(_not_saved())
    clock = connect(handler)

    with pytest.raises(NotPersistedError) as caught:
        await _set_one(clock)

    assert isinstance(caught.value, InsufficientStorageError)
    assert (caught.value.status, caught.value.code) == (507, "insufficientStorage")
    # The change is active and the call is idempotent: it is not repeated here.
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_another_507_is_not_a_missing_save(connect: Connect) -> None:
    handler = _Clock(error_answer(507, "insufficientStorage"))
    clock = connect(handler)

    with pytest.raises(InsufficientStorageError) as caught:
        await _set_one(clock)

    assert not isinstance(caught.value, NotPersistedError)
    assert len(handler.requests) == 1


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _set_one(clock)

    assert _sent(handler.requests) == [("PUT", _ORDER)] * 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _set_one(clock)

    assert _sent(handler.requests) == [("PUT", _ORDER)] * 3


@pytest.mark.parametrize("content", [b"", b"<html></html>", b"[]", b'{"ok":false}'])
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _set_one(clock)


async def test_no_capabilities_are_asked_for_with_a_small_body(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_one(clock)

    assert [request.url.path.encode() for request in handler.requests] == [_ORDER]


async def test_a_body_at_the_small_limit_is_sent_without_asking(
    connect: Connect,
) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)
    order = _body_of_size(SMALL_LIMIT)

    await _set(clock, [], order)

    (request,) = handler.requests
    assert request.url.raw_path == _ORDER
    assert len(request.read()) == SMALL_LIMIT


async def test_a_body_above_the_small_limit_is_refused_for_a_small_clock(
    connect: Connect,
) -> None:
    handler = _CapableClock(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _set(clock, [], _body_of_size(SMALL_LIMIT + 1))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]


async def test_a_body_above_the_small_limit_is_sent_to_a_large_clock(
    connect: Connect,
) -> None:
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    await _set(clock, [], _body_of_size(SMALL_LIMIT + 1))

    assert len(handler.requests[1].read()) == SMALL_LIMIT + 1


async def test_a_body_above_two_mebibytes_is_refused(connect: Connect) -> None:
    handler = _CapableClock(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _set(clock, [], _body_of_size(LARGE_LIMIT + 1))

    assert [r.url.raw_path for r in handler.requests] == [_CAPABILITIES]
