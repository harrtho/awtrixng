"""Tests that the pairing key of ``script_host.act`` is kept nowhere.

Every check is made as a boolean first, so that a failed assertion cannot print
the key.
"""

import pickle
import traceback
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import (
    AwtrixClient,
    AwtrixError,
    ConnectionFailed,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._requests.script_host import act_script_host
from tests.answers import LINUX_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, resolve

_KEY = "SECRET-5519-pairing-key-zk"
_CAPABILITIES = "/api/v1/capabilities"


def _clock(answer: Callable[[], httpx.Response]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        return answer()

    return handler


def _chain(error: BaseException) -> list[BaseException]:
    """Return the exception, its causes and its contexts."""
    seen: list[BaseException] = []
    todo: list[BaseException | None] = [error]
    while todo:
        current = todo.pop()
        if current is None or any(current is other for other in seen):
            continue
        seen.append(current)
        todo.extend([current.__cause__, current.__context__])
    return seen


def _holds(value: object, *, depth: int = 0, seen: set[int] | None = None) -> bool:
    """Tell whether the key is in a value, its attributes and its contents."""
    seen = set() if seen is None else seen
    if id(value) in seen or depth > 12:
        return False
    seen.add(id(value))
    if isinstance(value, str):
        return _KEY in value
    if isinstance(value, bytes | bytearray):
        return _KEY.encode() in bytes(value)
    if isinstance(value, SecretStr):
        # The secret itself is the content of the object.
        return False
    if isinstance(value, dict):
        return any(
            _holds(item, depth=depth + 1, seen=seen)
            for pair in value.items()
            for item in pair
        )
    if isinstance(value, list | tuple | set | frozenset):
        return any(_holds(item, depth=depth + 1, seen=seen) for item in value)
    if isinstance(value, httpx.Client | httpx.AsyncClient):
        # What httpx keeps is the transport of the test and its own state.
        return False
    members = getattr(value, "__dict__", None)
    if members is None:
        return False
    return _holds(members, depth=depth + 1, seen=seen)


def _exposures(error: BaseException) -> list[bool]:
    shown = ["".join(traceback.format_exception(link)) for link in _chain(error)] + [
        str(link) + repr(link) for link in _chain(error)
    ]
    return [_KEY in text for text in shown] + [
        _holds(link.__dict__) or _holds(link.args) for link in _chain(error)
    ]


async def _act(clock: Driver, key: str | SecretStr) -> object:
    return await resolve(clock.client.script_host.act(key, "next"))


@pytest.mark.parametrize("key_type", [str, SecretStr])
async def test_neither_the_client_nor_its_resource_keeps_the_key(
    connect: Connect, key_type: type
) -> None:
    clock = connect(_clock(lambda: httpx.Response(200, json={"ok": True})))

    await _act(clock, key_type(_KEY))

    held = [
        _holds(clock.client.__dict__),
        _holds(clock.client.script_host.__dict__),
        _holds(clock.client._config),
        _KEY in repr(clock.client),
        _KEY in repr(clock.client.script_host),
        _KEY in repr(clock.client._config),
    ]
    assert not any(held)


@pytest.mark.parametrize(
    "answer",
    [
        lambda: error_answer(400, "invalidJson"),
        lambda: error_answer(401, "unauthorized"),
        lambda: error_answer(404, "notFound"),
        lambda: error_answer(405, "methodNotAllowed"),
        lambda: error_answer(422, "validationFailed"),
        lambda: error_answer(503, "serviceBusy"),
        lambda: error_answer(500, "boom"),
        lambda: httpx.Response(200, json={"ok": False}),
        lambda: httpx.Response(200, content=b"not json"),
    ],
)
async def test_no_error_of_an_act_shows_the_key_in_any_form(
    connect: Connect, answer: Callable[[], httpx.Response]
) -> None:
    clock = connect(_clock(answer), max_retries=0)

    with pytest.raises(AwtrixError) as caught:
        await _act(clock, _KEY)

    assert not any(_exposures(caught.value))


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("refused"),
        httpx.ReadTimeout("slow"),
        httpx.RemoteProtocolError("closed"),
    ],
    ids=["connect", "timeout", "protocol"],
)
async def test_a_failed_connection_keeps_no_key_in_the_error_or_its_chain(
    connect: Connect, failure: httpx.RequestError
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        raise failure

    clock = connect(handler)

    with pytest.raises((ConnectionFailed, RequestTimeout, InvalidResponseError)) as c:
        await _act(clock, _KEY)

    assert not any(_exposures(c.value))
    # The error of httpx holds the request, with its headers, if it is kept.
    assert all(link.__dict__.get("_request") is None for link in _chain(c.value))


@pytest.mark.parametrize(
    "call",
    [
        lambda: act_script_host("", "next"),
        lambda: act_script_host(_KEY + " ", "next"),
        lambda: act_script_host(_KEY + "\n", "next"),
        lambda: act_script_host(_KEY + "\u00fc", "next"),
        lambda: act_script_host(_KEY, ""),
        lambda: act_script_host(_KEY, "next", {"a": object()}),
        lambda: act_script_host(_KEY, "next", {"act": 1}),
        lambda: act_script_host(_KEY, "next", {"key": _KEY}),
        lambda: act_script_host(_KEY, "next", {"a": SecretStr(_KEY)}),
        lambda: act_script_host(_KEY, "next", {1: _KEY}),  # type: ignore[dict-item]
        lambda: act_script_host(_KEY, "next", [_KEY]),  # type: ignore[arg-type]
        lambda: act_script_host(SecretStr(_KEY + " "), "next"),
    ],
)
def test_a_refused_input_shows_no_key_in_the_error_or_its_chain(
    call: Callable[[], object],
) -> None:
    with pytest.raises((TypeError, ValueError)) as caught:
        call()

    assert not any(_exposures(caught.value))


def test_the_operation_shows_no_key_in_its_repr_or_dump() -> None:
    operation = act_script_host(_KEY, "next", {"app": "a"})

    shown = [
        _KEY in repr(operation),
        _KEY in str(operation),
        _KEY in repr(operation.bearer),
        _KEY in str(operation.bearer),
        _KEY in repr(operation.__dict__.get("bearer")),
    ]
    assert not any(shown)
    assert _KEY not in repr(operation.json_body)


@pytest.mark.parametrize("key_type", [str, SecretStr])
def test_a_secret_str_of_the_caller_is_not_changed_or_kept(key_type: type) -> None:
    secret = SecretStr(_KEY)
    before = repr(secret)

    operation = act_script_host(secret if key_type is SecretStr else _KEY, "next")

    assert repr(secret) == before
    assert secret.get_secret_value() == _KEY
    assert operation.bearer is not secret


def test_a_client_with_a_transport_error_keeps_no_key_in_the_traceback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        raise httpx.ConnectError(f"cannot reach {request.url}")

    with (
        AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock,
        pytest.raises(ConnectionFailed) as caught,
    ):
        clock.script_host.act(_KEY, "next")

    assert not any(_exposures(caught.value))


def _pickled_without_the_key(value: object) -> bool:
    """Tell whether pickling the value shows no key, or is refused."""
    try:
        data = pickle.dumps(value)
    except Exception:  # noqa: BLE001
        # A value that cannot be pickled carries nothing.
        return True
    return _KEY.encode() not in data


@pytest.mark.parametrize("status", [401, 404, 422])
async def test_a_pickled_error_of_an_act_carries_no_key(
    connect: Connect, status: int
) -> None:
    clock = connect(_clock(lambda: error_answer(status, "refused")), max_retries=0)

    with pytest.raises(AwtrixError) as caught:
        await _act(clock, _KEY)

    assert all(_pickled_without_the_key(link) for link in _chain(caught.value))


async def test_the_pickled_resources_carry_no_key(
    connect: Connect,
) -> None:
    clock = connect(_clock(lambda: httpx.Response(200, json={"ok": True})))

    await _act(clock, _KEY)

    assert _pickled_without_the_key(clock.client.script_host)
    assert _pickled_without_the_key(clock.client)
