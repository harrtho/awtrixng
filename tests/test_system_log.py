"""Tests that nothing about the configuration of the system is logged."""

import json
import logging
from typing import Any

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import AwtrixError, InvalidResponseError, SystemUpdate
from awtrixng._requests.system import update_system
from tests.answers import SYSTEM_LINUX
from tests.clients import Connect, Driver, resolve

_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}
_LOGGERS = ("awtrixng", "httpx", "httpcore")


def _levels(caplog: pytest.LogCaptureFixture) -> None:
    for name in _LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)


def _echo(status: int) -> httpx.Response:
    """Return an error answer that repeats the secrets, as a server could."""
    body = {"error": {"code": "echo", "message": " ".join(_SECRETS.values())}}
    return httpx.Response(status, json=body)


async def _get(clock: Driver, *, include_secrets: bool) -> object:
    return await resolve(clock.client.system.get(include_secrets=include_secrets))


@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_a_read_holds_no_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture, include_secrets: bool
) -> None:
    clock = connect(
        lambda request: httpx.Response(200, json={**SYSTEM_LINUX, **_SECRETS})
    )
    _levels(caplog)

    await _get(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


@pytest.mark.parametrize("status", [401, 403, 500])
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_the_log_of_an_error_that_echoes_the_secrets_holds_none(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
    status: int,
    include_secrets: bool,
) -> None:
    clock = connect(lambda request: _echo(status))
    _levels(caplog)

    with pytest.raises(AwtrixError):
        await _get(clock, include_secrets=include_secrets)

    assert caplog.records
    assert _MARK not in caplog.text


async def test_the_log_of_an_answer_that_cannot_be_read_holds_no_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(
        lambda request: httpx.Response(200, json={"mqttPort": "x", **_SECRETS})
    )
    _levels(caplog)

    with pytest.raises(InvalidResponseError):
        await _get(clock, include_secrets=True)

    assert _MARK not in caplog.text


_UPDATE_SECRETS = {
    "wifi_pass": f"{_MARK}-wifi",
    "mqtt_pass": f"{_MARK}-mqtt",
    "auth_pass": f"{_MARK}-auth",
    "script_host_key": f"{_MARK}-key",
}


def _update() -> SystemUpdate:
    return SystemUpdate(**_UPDATE_SECRETS)  # type: ignore[arg-type]


def _echoing(request: httpx.Request) -> httpx.Response:
    """Return an answer that repeats the body of the request, as a server could."""
    return httpx.Response(200, json={**SYSTEM_LINUX, **json.loads(request.content)})


def _echoing_error(request: httpx.Request) -> httpx.Response:
    body = {"error": {"code": "echo", "message": request.content.decode()}}
    return httpx.Response(422, json=body)


def _chain(error: BaseException | None) -> list[BaseException]:
    chain: list[BaseException] = []
    while error is not None and error not in chain:
        chain.append(error)
        error = error.__cause__ or error.__context__
    return chain


@pytest.mark.parametrize(
    "handler",
    [
        _echoing,
        lambda request: httpx.Response(200, json=SYSTEM_LINUX),
        lambda request: _echo(500),
        _echoing_error,
        lambda request: httpx.Response(200, json={"mqttPort": "x", **_SECRETS}),
    ],
    ids=["echo", "plain", "error-echo", "422-echo", "unreadable"],
)
async def test_the_log_of_a_change_holds_no_secret(
    connect: Connect, caplog: pytest.LogCaptureFixture, handler: Any
) -> None:
    clock = connect(handler)
    _levels(caplog)

    try:
        await resolve(clock.client.system.update(_update()))
    except AwtrixError:
        pass

    assert caplog.records
    assert _MARK not in caplog.text
    assert not any(_MARK in record.getMessage() for record in caplog.records)
    assert not any(_MARK in str(record.args) for record in caplog.records)


def _unreadable(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"mqttPort": request.content.decode()})


@pytest.mark.parametrize(
    "handler",
    [
        _unreadable,
        lambda request: httpx.Response(200, content=b"<html>" + request.content),
        lambda request: httpx.Response(200, json=[request.content.decode()]),
    ],
    ids=["wrong-type", "html", "array"],
)
async def test_an_answer_that_cannot_be_read_shows_no_secret_in_its_chain(
    connect: Connect, handler: Any
) -> None:
    clock = connect(handler)

    with pytest.raises(AwtrixError) as caught:
        await resolve(clock.client.system.update(_update()))

    for link in _chain(caught.value):
        assert _MARK not in str(link)
        assert _MARK not in repr(link)
        assert _MARK not in " ".join(str(arg) for arg in link.args)


async def test_the_models_and_the_operation_show_no_secret_after_a_change(
    connect: Connect,
) -> None:
    update = _update()
    clock = connect(_echoing)

    config = await resolve(clock.client.system.update(update))

    for shown in (
        repr(update),
        str(update),
        update.model_dump_json(),
        str(update.model_dump()),
        repr(update_system(update)),
        repr(config),
        str(config),
        config.model_dump_json(),
        str(config.model_dump()),
    ):
        assert _MARK not in shown
    assert config.wifi_pass is not None
    assert config.wifi_pass.get_secret_value() == _UPDATE_SECRETS["wifi_pass"]


@pytest.mark.parametrize("name", list(_UPDATE_SECRETS))
async def test_an_empty_secret_is_refused_without_a_log_or_a_value(
    connect: Connect, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    clock = connect(_echoing)
    _levels(caplog)

    with pytest.raises(ValidationError) as caught:
        SystemUpdate(**{name: ""})  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)
    assert caplog.text == ""
    assert clock is not None


@pytest.mark.parametrize("status", [400, 422, 500])
async def test_an_error_carries_the_message_of_the_clock_as_it_was_sent(
    connect: Connect, caplog: pytest.LogCaptureFixture, status: int
) -> None:
    # This pins the behaviour and claims no secret-freeness: a clock that echoes
    # a value in its message would show it in the exception.
    def echoing(request: httpx.Request) -> httpx.Response:
        body = {"error": {"code": "echo", "message": request.content.decode()}}
        return httpx.Response(status, json=body)

    clock = connect(echoing)
    _levels(caplog)

    with pytest.raises(AwtrixError) as caught:
        await resolve(clock.client.system.update(_update()))

    sent = f"{_MARK}-wifi"
    assert sent in str(caught.value)
    assert sent in repr(caught.value) or sent in " ".join(map(str, caught.value.args))
    assert caplog.records
    assert _MARK not in caplog.text


def _refusals() -> list[Any]:
    constructed: dict[str, Any] = {"wifi_pass": "", "hostname": f"{_MARK}-host"}
    changed = SystemUpdate(hostname="clock", mqtt_host=f"{_MARK}-host")
    changed.__dict__["mqtt_port"] = f"{_MARK}-port"
    changed.model_fields_set.add("mqtt_port")
    return [
        f"{_MARK}-text",
        None,
        SystemUpdate(),
        SystemUpdate.model_construct(**constructed),
        SystemUpdate.model_construct(auth_pass=SecretStr("")),
        changed,
    ]


@pytest.mark.parametrize("index", range(6))
async def test_a_refusal_of_the_library_shows_no_value_in_its_chain(
    connect: Connect, caplog: pytest.LogCaptureFixture, index: int
) -> None:
    handler = _Count()
    clock = connect(handler)
    _levels(caplog)

    with pytest.raises(ValueError) as caught:
        await resolve(clock.client.system.update(_refusals()[index]))

    assert handler.calls == 0
    assert _MARK not in caplog.text
    for link in _chain(caught.value):
        assert _MARK not in str(link)
        assert _MARK not in repr(link)
        assert _MARK not in " ".join(str(arg) for arg in link.args)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


class _Count:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        return httpx.Response(200, json=SYSTEM_LINUX)
