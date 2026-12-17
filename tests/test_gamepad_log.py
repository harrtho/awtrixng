"""Tests that no name or address of a controller is logged or shown in an error."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from awtrixng import ApiError, AwtrixError, InvalidResponseError
from awtrixng._requests.gamepad import start_remote_gamepad
from tests.clients import Connect, resolve

_MARK = "MARKER-8842-vt"
_ADDRESS = "00:00:5E:00:53:01"
_CAPABILITIES = "/api/v1/capabilities"
_LOGGERS = ("awtrixng", "httpx", "httpcore")
_READY: dict[str, Any] = {
    "id": 1,
    "state": "ready",
    "name": f"{_MARK}-pad",
    "address": _ADDRESS,
    "player": 1,
}


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _clock(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "linux"}, "gamepad": True}
            )
        return answer

    return handler


async def test_the_log_of_a_read_holds_no_name_and_no_address(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        _clock(httpx.Response(200, json={"devices": [_READY], "remotes": []}))
    )
    _levels(caplog)

    state = await resolve(clock.client.gamepad.state())

    assert state.devices[0].name == f"{_MARK}-pad"
    assert caplog.records
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


@pytest.mark.parametrize(
    "answer",
    [
        lambda: httpx.Response(200, json={"devices": [{**_READY, "name": 5}]}),
        lambda: httpx.Response(200, json={"devices": f"{_MARK}-{_ADDRESS}"}),
        lambda: httpx.Response(200, text=f"<html>{_MARK} {_ADDRESS}</html>"),
    ],
    ids=["wrong-type", "wrong-devices", "html"],
)
async def test_an_answer_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[], httpx.Response],
) -> None:
    clock = connect(_clock(answer()))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.gamepad.state())

    assert _MARK not in str(caught.value)
    assert _ADDRESS not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


async def test_the_text_of_an_error_of_the_clock_is_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"error": {"code": "internal", "message": f"{_MARK} {_ADDRESS}"}}
    clock = connect(_clock(httpx.Response(500, json=body)))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await resolve(clock.client.gamepad.state())

    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


def _bluetooth(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "tc002"}, "gamepad": True, "ble": True}
            )
        return answer

    return handler


@pytest.mark.parametrize(
    "body",
    [
        {"ok": True, "id": f"{_MARK}-{_ADDRESS}"},
        {"ok": True, "id": 7},
        {"ok": True, "id": True},
        {"ok": True},
    ],
    ids=["text", "out-of-range", "bool", "missing"],
)
async def test_a_bad_slot_in_the_answer_of_pairing_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture, body: dict[str, Any]
) -> None:
    clock = connect(_bluetooth(httpx.Response(200, json=body)))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.gamepad.pair())

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _ADDRESS not in str(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


@pytest.mark.parametrize(
    ("status", "code"), [(409, "gamepadsFull"), (503, "unavailable")]
)
async def test_the_message_of_a_refused_pairing_is_shown_but_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int, code: str
) -> None:
    body = {"error": {"code": code, "message": f"{_MARK} {_ADDRESS}"}}
    clock = connect(_bluetooth(httpx.Response(status, json=body)))
    _levels(caplog)

    with pytest.raises(ApiError) as caught:
        await resolve(clock.client.gamepad.pair())

    assert caught.value.code == code
    assert _MARK in str(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


@pytest.mark.parametrize(
    "slot",
    [f"{_MARK}-{_ADDRESS}", 7, True, None],
    ids=["text", "range", "bool", "none"],
)
async def test_a_slot_that_is_refused_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture, slot: Any
) -> None:
    clock = connect(_bluetooth(httpx.Response(200, json={"ok": True})))
    _levels(caplog)

    with pytest.raises(ValueError, match="slot must be") as caught:
        await resolve(clock.client.gamepad.forget(slot))

    assert _MARK not in str(caught.value)
    assert _ADDRESS not in str(caught.value)
    assert "7" not in str(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


async def test_an_answer_of_forgetting_that_is_no_success_is_not_logged_or_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    body = {"ok": False, "name": f"{_MARK}-pad", "address": _ADDRESS}
    clock = connect(_bluetooth(httpx.Response(200, json=body)))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.gamepad.forget(1))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _ADDRESS not in str(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


@pytest.mark.parametrize(
    ("status", "code"), [(404, "notFound"), (503, "unavailable"), (500, "internal")]
)
async def test_the_message_of_a_refused_forgetting_is_shown_but_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int, code: str
) -> None:
    body = {"error": {"code": code, "message": f"{_MARK} {_ADDRESS}"}}
    clock = connect(_bluetooth(httpx.Response(status, json=body)))
    _levels(caplog)

    with pytest.raises(ApiError) as caught:
        await resolve(clock.client.gamepad.forget(2))

    assert caught.value.code == code
    assert _MARK in str(caught.value)
    assert _MARK not in caplog.text
    assert _ADDRESS not in caplog.text


# The token of a phone is a secret: it is the only authentication of the
# datagrams, and it travels in clear.
_TOKEN = "00112233445566778899aabbccddeeff"
_SESSION: dict[str, Any] = {"port": 4214, "token": _TOKEN, "player": 2, "session": 5}


def _remote(answer: httpx.Response) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _CAPABILITIES:
            return httpx.Response(
                200, json={"platform": {"id": "linux"}, "gamepadRemote": True}
            )
        return answer

    return handler


async def test_the_token_of_a_session_is_not_logged_or_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_remote(httpx.Response(200, json=_SESSION)))
    _levels(caplog)

    session = await resolve(clock.client.gamepad.start_remote("Probe", 2))

    assert session.token.get_secret_value() == _TOKEN
    assert caplog.records
    assert _TOKEN not in caplog.text
    assert _TOKEN not in repr(session)
    assert _TOKEN not in str(session)
    assert _TOKEN not in session.model_dump_json()
    assert _TOKEN not in str(session.model_dump())


@pytest.mark.parametrize(
    "content",
    [
        {**_SESSION, "token": _TOKEN + "0"},
        {**_SESSION, "token": _TOKEN[:-1]},
        {**_SESSION, "player": 9},
        {k: v for k, v in _SESSION.items() if k != "port"},
    ],
    ids=["long-token", "short-token", "player", "no-port"],
)
async def test_an_answer_with_a_token_that_cannot_be_read_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture, content: dict[str, Any]
) -> None:
    clock = connect(_remote(httpx.Response(200, json=content)))
    _levels(caplog)

    with pytest.raises(InvalidResponseError) as caught:
        await resolve(clock.client.gamepad.start_remote())

    for text in (str(caught.value), repr(caught.value), caplog.text):
        assert _TOKEN not in text
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


async def test_a_name_that_is_refused_is_neither_logged_nor_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    name = f"{_MARK}-" + "x" * 40
    clock = connect(_remote(httpx.Response(200, json=_SESSION)))
    _levels(caplog)

    with pytest.raises(ValueError, match="name must") as caught:
        await resolve(clock.client.gamepad.start_remote(name))

    assert _MARK not in str(caught.value)
    assert _MARK not in caplog.text


async def test_the_name_that_is_sent_is_not_the_token_and_no_body_is_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_remote(httpx.Response(200, json=_SESSION)))
    _levels(caplog)

    await resolve(clock.client.gamepad.start_remote(f"{_MARK}-phone", 1))

    assert _TOKEN not in caplog.text
    assert _MARK not in caplog.text


@pytest.mark.parametrize(
    ("status", "code"), [(400, "invalidName"), (503, "unavailable"), (500, "internal")]
)
async def test_the_message_of_a_refused_start_is_shown_but_not_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int, code: str
) -> None:
    body = {"error": {"code": code, "message": f"{_MARK} {_TOKEN}"}}
    clock = connect(_remote(httpx.Response(status, json=body)))
    _levels(caplog)

    with pytest.raises(ApiError) as caught:
        await resolve(clock.client.gamepad.start_remote())

    assert caught.value.code == code
    assert _MARK in str(caught.value)
    assert _MARK not in caplog.text
    assert _TOKEN not in caplog.text


def test_the_operation_does_not_show_what_it_sends() -> None:
    operation = start_remote_gamepad(f"{_MARK}-phone", 2)

    assert _MARK not in repr(operation)


async def test_ending_a_session_logs_no_token_and_no_session_text(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_remote(httpx.Response(200, json={"ok": True})))
    _levels(caplog)

    await resolve(clock.client.gamepad.stop_remote(5))

    assert caplog.records
    assert _TOKEN not in caplog.text


@pytest.mark.parametrize("session", [True, 0, 2**32, "7", None])
async def test_a_session_that_is_refused_is_not_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture, session: Any
) -> None:
    clock = connect(_remote(httpx.Response(200, json={"ok": True})))
    _levels(caplog)

    with pytest.raises(ValueError, match="session must") as caught:
        await resolve(clock.client.gamepad.stop_remote(session))

    assert str(2**32) not in str(caught.value)
