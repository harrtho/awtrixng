"""Tests for the pairing key that an operation sends as a Bearer token."""

import json
import logging
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import ApiError
from awtrixng._requests.base import BasicAuth, Operation, parse_ok
from awtrixng._transport import client_config, request_arguments
from tests.clients import Connect, ok_answer

_KEY = "0123456789abcdef-made-up-key-5519"
_BUSY = {"error": {"code": "serviceBusy", "message": "busy"}}


def _operation(**options: Any) -> Operation[None]:
    options.setdefault("bearer", SecretStr(_KEY))
    return Operation(method="POST", path="/a", parse=parse_ok, **options)


def _config(username: str | None = None, password: str | None = None) -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=username,
        password=password,
        timeout=5.0,
        upload_timeout=5.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _unseen(error: BaseException) -> bool:
    """Tell, as a bool so that a failure shows nothing, that no key is in an error."""
    shown = [str(error), repr(error), *map(str, error.args)]
    return not any(_KEY in text for text in shown)


def test_the_arguments_hold_one_bearer_header_and_no_http_auth() -> None:
    arguments = request_arguments(_config(), _operation())

    assert arguments["headers"] == {"Authorization": f"Bearer {_KEY}"}
    assert arguments["auth"] is None


def test_the_login_of_the_client_is_not_sent_with_the_key() -> None:
    arguments = request_arguments(_config("admin", "hunter2"), _operation())

    assert arguments["auth"] is None
    assert list(arguments["headers"]) == ["Authorization"]
    assert "Basic" not in arguments["headers"]["Authorization"]


def test_a_body_and_the_key_are_sent_together() -> None:
    operation = _operation(json_body={"act": "next"})

    arguments = request_arguments(_config(), operation)

    assert arguments["content"] == b'{"act":"next"}'
    assert arguments["headers"] == {
        "Authorization": f"Bearer {_KEY}",
        "Content-Type": "application/json",
    }


def test_an_operation_without_a_key_sets_no_authorization_header() -> None:
    operation = Operation(method="POST", path="/a", parse=parse_ok)

    assert "Authorization" not in request_arguments(_config(), operation)["headers"]


def test_an_operation_with_a_login_of_its_own_is_unchanged() -> None:
    operation = Operation(
        method="GET",
        path="/a",
        parse=parse_ok,
        auth=BasicAuth("other", SecretStr("secret")),
    )

    arguments = request_arguments(_config("admin", "hunter2"), operation)

    assert isinstance(arguments["auth"], httpx.BasicAuth)
    assert "Authorization" not in arguments["headers"]


def test_the_key_is_not_part_of_the_repr_of_the_operation() -> None:
    operation = _operation()

    shown = repr(operation) + str(operation) + repr(operation.bearer)

    assert _KEY not in shown
    assert "bearer" not in repr(operation)


def test_a_key_and_a_login_exclude_each_other() -> None:
    with pytest.raises(ValueError, match="a bearer key or a login") as caught:
        _operation(auth=BasicAuth("other", SecretStr("secret")))

    assert _unseen(caught.value)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize(
    "name", ["Authorization", "authorization", "AUTHORIZATION", "aUtHoRiZaTiOn"]
)
def test_a_key_and_an_authorization_header_exclude_each_other(name: str) -> None:
    with pytest.raises(ValueError, match="sets no Authorization header") as caught:
        _operation(headers={name: "Basic abc-made-up"})

    assert _unseen(caught.value)
    assert "abc-made-up" not in str(caught.value)


def test_other_headers_are_sent_with_the_key() -> None:
    arguments = request_arguments(_config(), _operation(headers={"X-Other": "1"}))

    assert arguments["headers"] == {"X-Other": "1", "Authorization": f"Bearer {_KEY}"}


@pytest.mark.parametrize("bad", [_KEY, b"x", 5, ["x"], object()])
def test_a_key_that_is_not_a_secret_str_is_refused(bad: object) -> None:
    with pytest.raises(ValueError, match="must be a SecretStr") as caught:
        _operation(bearer=bad)

    assert _unseen(caught.value)


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        _operation(bearer=SecretStr(""))


@pytest.mark.parametrize(
    "key",
    [
        f"{_KEY}\r\nX-Other: 1",
        f"{_KEY}\n",
        f"{_KEY}\r",
        f"{_KEY}\x00",
        f"{_KEY}-\u00fc",
        f"{_KEY}\ud800",
        f"{_KEY}\x7f",
        f"{_KEY} ",
    ],
)
def test_a_key_that_cannot_be_a_header_is_refused_without_showing_it(
    key: str,
) -> None:
    operation = _operation(bearer=SecretStr(key))

    with pytest.raises(ValueError, match="invalid name or value") as caught:
        request_arguments(_config(), operation)

    assert type(caught.value) is ValueError
    assert _unseen(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def _sent(requests: list[httpx.Request]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok_answer(request)

    return handler


async def test_exactly_one_authorization_header_goes_out_with_both_clients(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []
    driver = connect(_sent(requests), username="admin", password="hunter2")

    await driver.send(_operation(json_body={"act": "next"}))

    assert len(requests) == 1
    values = requests[0].headers.get_list("authorization")
    assert values == [f"Bearer {_KEY}"]
    assert requests[0].content == b'{"act":"next"}'


async def test_a_login_of_the_client_goes_out_for_an_operation_without_a_key(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []
    driver = connect(_sent(requests), username="admin", password="hunter2")

    await driver.send(Operation(method="POST", path="/a", parse=parse_ok))

    values = requests[0].headers.get_list("authorization")
    assert len(values) == 1
    assert values[0].startswith("Basic ")


async def test_a_busy_clock_gets_the_same_key_again(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503, json=_BUSY)
        return ok_answer(request)

    driver = connect(handler, username="admin", password="hunter2")

    await driver.send(_operation())

    assert len(requests) == 2
    assert [r.headers.get_list("authorization") for r in requests] == [
        [f"Bearer {_KEY}"],
        [f"Bearer {_KEY}"],
    ]
    assert len(driver.sleeps) == 1


async def test_the_environment_adds_no_credentials(
    connect: Connect, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    netrc = tmp_path / "netrc"
    netrc.write_text("machine clock.invalid login netrc-user password netrc-pass\n")
    monkeypatch.setenv("NETRC", str(netrc))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    requests: list[httpx.Request] = []
    driver = connect(_sent(requests))

    arguments = request_arguments(_config(), _operation())
    await driver.send(_operation())

    assert arguments["auth"] is None
    assert arguments["headers"] == {"Authorization": f"Bearer {_KEY}"}
    assert "netrc" not in arguments["url"]
    assert requests[0].headers.get_list("authorization") == [f"Bearer {_KEY}"]
    assert requests[0].url.userinfo == b""


async def test_a_redirect_is_not_followed_with_the_key(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(302, headers={"Location": "http://other.invalid/x"})

    driver = connect(handler)

    with pytest.raises(ApiError) as caught:
        await driver.send(_operation())

    assert caught.value.status == 302
    assert [r.url.host for r in requests] == ["clock.invalid"]


async def test_no_log_record_holds_the_key(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    for name in ("awtrixng", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.DEBUG)
    driver = connect(ok_answer, username="admin", password="hunter2")

    await driver.send(_operation(json_body={"act": "next"}))

    leaked = _KEY in caplog.text or any(
        _KEY in json.dumps(record.__dict__, default=str) for record in caplog.records
    )
    assert not leaked
    assert "hunter2" not in caplog.text
