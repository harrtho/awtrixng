"""Tests for the rules that both clients follow."""

import base64
import json
import math
from collections.abc import Mapping
from dataclasses import replace
from threading import TIMEOUT_MAX
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import (
    AwtrixError,
    ConnectionFailed,
    InvalidResponseError,
    RequestTimeout,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import (
    BasicAuth,
    FilePart,
    Operation,
    RawContent,
    parse_ok,
)
from awtrixng._transport import (
    ClientConfig,
    base_url,
    check_web_ui,
    client_config,
    drop_location,
    no_cookies,
    request_arguments,
    request_failure,
    retry_delay,
)

_BUSY = json.dumps({"error": {"code": "serviceBusy", "message": "busy"}}).encode()


def _basic(username: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


def _authorization(auth: httpx.Auth | None) -> str:
    assert auth is not None
    request = next(auth.sync_auth_flow(httpx.Request("GET", "http://clock.invalid/")))
    return request.headers["Authorization"]


def _config(
    username: str | None = None,
    password: str | SecretStr | None = None,
    max_retries: int = 3,
) -> ClientConfig:
    return client_config(
        "clock.invalid",
        port=None,
        username=username,
        password=password,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=max_retries,
        allow_web_ui_routes=False,
    )


@pytest.mark.parametrize(
    ("host", "url"),
    [
        ("awtrix", "http://awtrix:80"),
        ("awtrix.local", "http://awtrix.local:80"),
        ("awtrix.local.", "http://awtrix.local.:80"),
        ("awtrix_a1b2-c3", "http://awtrix_a1b2-c3:80"),
        ("uhr-küche.local", "http://uhr-küche.local:80"),
        ("awtrix.local:8080", "http://awtrix.local:8080"),
        ("192.168.1.20", "http://192.168.1.20:80"),
        ("192.168.1.20:1", "http://192.168.1.20:1"),
        ("192.168.1.20:65535", "http://192.168.1.20:65535"),
        ("http://awtrix.local", "http://awtrix.local:80"),
        ("HTTP://awtrix.local:8080", "http://awtrix.local:8080"),
        ("[::1]", "http://[::1]:80"),
        ("[fe80::1%en0]", "http://[fe80::1%en0]:80"),
        ("[2001:db8::1]:8080", "http://[2001:db8::1]:8080"),
        ("http://[2001:db8::1]", "http://[2001:db8::1]:80"),
        ("http://[::ffff:192.168.1.20]:81", "http://[::ffff:192.168.1.20]:81"),
        ("awtrix/", "http://awtrix:80"),
        ("http://awtrix/", "http://awtrix:80"),
        ("awtrix:8080/", "http://awtrix:8080"),
        ("[::1]/", "http://[::1]:80"),
        ("a" * 63, f"http://{'a' * 63}:80"),
        (f"{'a' * 63}.local.", f"http://{'a' * 63}.local.:80"),
    ],
)
def test_host_becomes_the_start_of_urls(host: str, url: str) -> None:
    assert base_url(host) == url


@pytest.mark.parametrize(
    ("host", "port", "origin"),
    [
        ("awtrix", None, "http://awtrix"),
        ("awtrix:80", None, "http://awtrix"),
        ("awtrix", 80, "http://awtrix"),
        ("awtrix.local:8080", None, "http://awtrix.local:8080"),
        ("awtrix.local", 8080, "http://awtrix.local:8080"),
        ("awtrix.local.", None, "http://awtrix.local."),
        ("192.168.1.20", None, "http://192.168.1.20"),
        ("192.168.1.20:81", None, "http://192.168.1.20:81"),
        ("[::1]", None, "http://[::1]"),
        ("[::1]", 80, "http://[::1]"),
        ("[::1]:8080", None, "http://[::1]:8080"),
        ("http://[2001:db8::1]", 8080, "http://[2001:db8::1]:8080"),
        ("AwTrix.LOCAL", None, "http://awtrix.local"),
        ("HTTP://AwTrix.LOCAL:8080", None, "http://awtrix.local:8080"),
        ("uhr-küche.local", None, "http://xn--uhr-kche-b6a.local"),
        ("uhr-küche.local:8080", None, "http://xn--uhr-kche-b6a.local:8080"),
        ("[fe80::1%en0]", None, "http://[fe80::1%en0]"),
    ],
)
def test_origin_is_the_address_of_the_clock(
    host: str, port: int | None, origin: str
) -> None:
    assert _config_with(port=port, host=host).origin == origin


@pytest.mark.parametrize(
    ("host", "port"),
    [
        ("awtrix", None),
        ("awtrix:8080", None),
        ("192.168.1.20", 80),
        ("[::1]", None),
        ("[::1]:8080", None),
        ("[fe80::1%en0]:81", None),
        ("AwTrix.LOCAL", None),
        ("uhr-küche.local", 8080),
    ],
)
def test_origin_equals_the_host_header_httpx_sends(host: str, port: int | None) -> None:
    config = _config_with(host=host, port=port)

    request = httpx.Client().build_request("GET", config.base_url + "/a")

    assert config.origin == "http://" + request.headers["Host"]


@pytest.mark.parametrize(
    ("host", "port"), [("awtrix", None), ("[::1]:8080", None), ("awtrix", 81)]
)
def test_origin_has_no_path_and_no_trailing_slash(host: str, port: int | None) -> None:
    origin = _config_with(host=host, port=port).origin

    assert httpx.URL(origin).path == "/"
    assert not origin.endswith("/")
    assert origin.startswith("http://")


@pytest.mark.parametrize(
    ("host", "url"),
    [
        ("awtrix.local", "http://awtrix.local:8080"),
        ("http://awtrix.local", "http://awtrix.local:8080"),
        ("[::1]", "http://[::1]:8080"),
    ],
)
def test_port_can_be_given_on_its_own(host: str, url: str) -> None:
    assert base_url(host, 8080) == url


@pytest.mark.parametrize(
    "host",
    [
        "",
        " ",
        " awtrix",
        "awtrix ",
        "awtrix\n",
        "aw trix",
        "aw\u00a0trix",
        "aw%41trix",
        "https://awtrix",
        "ftp://awtrix",
        "//awtrix",
        "http:/awtrix",
        "http://",
        "http://http://awtrix",
        "awtrix//",
        "awtrix/api",
        "awtrix/api/",
        "/awtrix",
        "http://awtrix//",
        "http://awtrix/api/v1",
        "awtrix/:80",
        ".",
        "..",
        ".awtrix",
        "a..b",
        "a..",
        "a。。b",
        "a" * 64,
        "a" * 64 + ".local",
        "awtrix." + "a" * 64,
        "ü" * 60,
        "[fe80::1%" + "a" * 64 + "]",
        "awtrix?a=1",
        "awtrix#a",
        "awtrix\\a",
        "admin@awtrix",
        "admin:hunter2@awtrix",
        "http://admin:hunter2@awtrix:80",
        "awtrix:",
        "awtrix:a",
        "awtrix:-1",
        "awtrix:80:80",
        "awtrix:123456",
        "::1",
        "fe80::1",
        "[]",
        "[::1",
        "::1]",
        "[awtrix]",
        "[192.168.1.20]",
        "[::1]a",
        "[::1%]",
        "[::1%/a]",
        "[1::2::3]",
        "256.1.1.1",
        "xn--",
        "xn--zz",
    ],
)
def test_invalid_host_is_rejected_without_showing_it(host: str) -> None:
    with pytest.raises(ValueError, match="host must be a name") as caught:
        base_url(host)

    assert "hunter2" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("host", "port"),
    [("awtrix:0", None), ("awtrix:65536", None), ("awtrix", 0), ("awtrix", 65536)],
)
def test_port_out_of_range_is_rejected(host: str, port: int | None) -> None:
    with pytest.raises(ValueError, match="from 1 to 65535"):
        base_url(host, port)


@pytest.mark.parametrize("host", ["awtrix", "awtrix:80", "awtrix/api"])
@pytest.mark.parametrize("port", ["80", b"80", 80.0, True])
def test_port_of_a_wrong_type_is_rejected(host: str, port: Any) -> None:
    with pytest.raises(TypeError, match="port must be an int"):
        base_url(host, port)


@pytest.mark.parametrize("host", ["awtrix:80", "http://awtrix:8080", "[::1]:80"])
@pytest.mark.parametrize("port", [80, 8080])
def test_port_given_twice_is_rejected(host: str, port: int) -> None:
    with pytest.raises(ValueError, match="not in both"):
        base_url(host, port)


@pytest.mark.parametrize(("username", "password"), [("admin", None), (None, "hunter2")])
def test_username_and_password_go_together(
    username: str | None, password: str | None
) -> None:
    with pytest.raises(ValueError, match="both username and password"):
        _config(username, password)


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("admin", "hunter2\ud800"),
        ("admin", SecretStr("hunter2\ud800")),
        ("\ud800", "hunter2"),
    ],
)
def test_credentials_that_cannot_be_encoded_are_not_shown(
    username: str, password: str | SecretStr
) -> None:
    with pytest.raises(ValueError, match="cannot be encoded") as caught:
        _config(username, password)

    assert "hunter2" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def _config_with(**arguments: Any) -> ClientConfig:
    defaults: dict[str, Any] = {
        "port": None,
        "username": None,
        "password": None,
        "timeout": 10.0,
        "upload_timeout": 120.0,
        "max_retries": 3,
        "allow_web_ui_routes": False,
    }
    options = {**defaults, **arguments}
    return client_config(options.pop("host", "clock.invalid"), **options)


@pytest.mark.parametrize("name", ["timeout", "upload_timeout"])
@pytest.mark.parametrize("seconds", [1, 0.001, TIMEOUT_MAX])
def test_timeout_is_accepted(name: str, seconds: float) -> None:
    assert getattr(_config_with(**{name: seconds}), name) == seconds


@pytest.mark.parametrize("name", ["timeout", "upload_timeout"])
@pytest.mark.parametrize(
    ("seconds", "error"),
    [
        (0, ValueError),
        (-1, ValueError),
        (-0.5, ValueError),
        (math.nan, ValueError),
        (math.inf, ValueError),
        (-math.inf, ValueError),
        (TIMEOUT_MAX * 2, ValueError),
        (10**400, ValueError),
        (None, TypeError),
        ("1", TypeError),
        (True, TypeError),
    ],
)
def test_invalid_timeout_is_rejected(
    name: str, seconds: object, error: type[Exception]
) -> None:
    with pytest.raises(error, match=f"^{name} must be"):
        _config_with(**{name: seconds})


@pytest.mark.parametrize(
    ("max_retries", "error"),
    [
        (-1, ValueError),
        (1.0, TypeError),
        (None, TypeError),
        ("1", TypeError),
        (True, TypeError),
    ],
)
def test_invalid_number_of_retries_is_rejected(
    max_retries: object, error: type[Exception]
) -> None:
    with pytest.raises(error, match=r"^max_retries must"):
        _config_with(max_retries=max_retries)


@pytest.mark.parametrize("username", ["a:b", ":", "admin:"])
def test_username_with_a_colon_is_rejected(username: str) -> None:
    with pytest.raises(ValueError, match="must not contain a colon") as caught:
        _config(username, "hunter2")

    assert "hunter2" not in str(caught.value)


def test_password_can_contain_a_colon() -> None:
    config = _config("admin", "a:b")
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    assert _authorization(request_arguments(config, operation)["auth"]) == _basic(
        "admin", "a:b"
    )


@pytest.mark.parametrize(
    ("username", "password"),
    [
        (1, "hunter2"),
        (b"admin", "hunter2"),
        (SecretStr("admin"), "hunter2"),
        ("admin", 8472),
        ("admin", b"hunter2"),
        ("admin", SecretStr(b"hunter2")),  # type: ignore[arg-type]
    ],
)
def test_credentials_of_a_wrong_type_are_rejected(
    username: object, password: object
) -> None:
    with pytest.raises(TypeError, match="must be a str") as caught:
        _config_with(username=username, password=password)

    assert "hunter2" not in str(caught.value)
    assert "8472" not in str(caught.value)


def test_configuration_does_not_show_the_password() -> None:
    config = _config("admin", "hunter2")

    assert config.auth is not None
    assert "hunter2" not in repr(config)


@pytest.mark.parametrize("password", ["hunter2", SecretStr("hunter2")])
def test_configuration_keeps_the_password_as_a_secret(
    password: str | SecretStr,
) -> None:
    config = _config("admin", password)

    assert isinstance(config.auth, BasicAuth)
    assert config.auth.username == "admin"
    assert isinstance(config.auth.password, SecretStr)
    assert config.auth.password.get_secret_value() == "hunter2"
    assert not any(isinstance(value, httpx.Auth) for value in vars(config).values())


def test_configuration_shows_neither_the_password_nor_its_encoding() -> None:
    config = _config("admin", "hunter2")
    shown = repr(config) + str(config) + repr(vars(config))
    encoded = base64.b64encode(b"admin:hunter2").decode()

    assert "hunter2" not in shown
    assert encoded not in shown
    assert "auth=" not in repr(config)
    assert "admin" not in repr(config)


def test_each_request_gets_its_own_http_auth() -> None:
    config = _config("admin", "hunter2")
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    first = request_arguments(config, operation)["auth"]
    second = request_arguments(config, operation)["auth"]

    assert isinstance(first, httpx.BasicAuth)
    assert isinstance(second, httpx.BasicAuth)
    assert first is not second
    assert _authorization(first) == _basic("admin", "hunter2")
    assert _authorization(second) == _basic("admin", "hunter2")


def test_request_without_credentials_has_no_http_auth() -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    assert request_arguments(_config(), operation)["auth"] is None


def test_arguments_of_a_request_without_a_body() -> None:
    operation = Operation(method="GET", path="/api/v1/device", parse=parse_ok)

    assert request_arguments(_config(), operation) == {
        "method": "GET",
        "url": "http://clock.invalid:80/api/v1/device",
        "params": None,
        "content": None,
        "headers": {},
        "auth": None,
        "timeout": 10.0,
    }


def test_arguments_of_a_json_request() -> None:
    operation = Operation(
        method="PUT",
        path="/a",
        parse=parse_ok,
        query={"dir": "/ICONS"},
        json_body={"text": "ä"},
        headers={"X-Extra": "1"},
        timeout=2.5,
    )

    arguments = request_arguments(_config(), operation)

    assert arguments["params"] == {"dir": "/ICONS"}
    assert arguments["content"] == b'{"text":"\xc3\xa4"}'
    assert arguments["headers"] == {
        "X-Extra": "1",
        "Content-Type": "application/json",
    }
    assert arguments["timeout"] == 2.5
    assert operation.headers == {"X-Extra": "1"}


@pytest.mark.parametrize("body", [None, False, 0, "", [], {}])
def test_every_json_value_can_be_a_body(body: object) -> None:
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body=body)

    arguments = request_arguments(_config(), operation)

    assert arguments["content"] == json.dumps(body).encode()


def test_arguments_of_a_raw_request() -> None:
    content = RawContent(b"\x00source", "text/plain; charset=utf-8")
    operation = Operation(method="PUT", path="/a", parse=parse_ok, content=content)

    arguments = request_arguments(_config(), operation)

    assert arguments["content"] == b"\x00source"
    assert arguments["headers"] == {"Content-Type": "text/plain; charset=utf-8"}


def test_operation_can_replace_the_credentials() -> None:
    config = _config("admin", "hunter2")
    plain = Operation(method="GET", path="/a", parse=parse_ok)
    other = Operation(
        method="GET",
        path="/a",
        parse=parse_ok,
        auth=BasicAuth("other", SecretStr("secret")),
    )

    assert _authorization(request_arguments(config, plain)["auth"]) == _basic(
        "admin", "hunter2"
    )
    assert _authorization(request_arguments(config, other)["auth"]) == _basic(
        "other", "secret"
    )


@pytest.mark.parametrize(
    "headers",
    [
        {"X-Key": ""},
        {"X-Key": "a b\tc"},
        {"!#$%&'*+.^_`|~09AZaz-": "!~"},
    ],
)
def test_valid_header_is_sent(headers: dict[str, str]) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok, headers=headers)

    assert request_arguments(_config(), operation)["headers"] == headers


def _assert_cannot_be_built(operation: Operation[object], match: str) -> None:
    with pytest.raises(ValueError, match=match) as caught:
        request_arguments(_config(), operation)

    assert type(caught.value) is ValueError
    assert "hunter2" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "headers",
    [
        {"X-Key": "hunter2-ü"},
        {"X-Key": "hunter2\ud800"},
        {"X-Key": "hunter2\r\nX-Other: 1"},
        {"X-Key": "hunter2\n"},
        {"X-Key": "hunter2\x00"},
        {"X-Key": " hunter2"},
        {"X-Key": "hunter2 "},
        {"X-hunter2-ü": "a"},
        {"X hunter2": "a"},
        {"hunter2:": "a"},
        {"": "hunter2"},
    ],
)
def test_invalid_header_is_rejected_without_showing_it(
    headers: dict[str, str],
) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok, headers=headers)

    _assert_cannot_be_built(operation, "header has an invalid name or value")


def test_content_type_is_checked_like_other_headers() -> None:
    content = RawContent(b"", "text/hunter2-ü")
    operation = Operation(method="PUT", path="/a", parse=parse_ok, content=content)

    _assert_cannot_be_built(operation, "header has an invalid name or value")


@pytest.mark.parametrize("query", [{"name": "hunter2\ud800"}, {"hunter2\ud800": "a"}])
def test_query_that_cannot_be_encoded_is_not_shown(
    query: Mapping[str, str],
) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok, query=query)

    _assert_cannot_be_built(operation, "query cannot be encoded")


def _web_ui_operation(**options: Any) -> Operation[None]:
    return Operation(
        method="POST",
        path="/a",
        parse=parse_ok,
        web_ui_header="X-Awtrix-Header",
        **options,
    )


def test_web_ui_operation_is_refused_unless_the_client_allows_it() -> None:
    with pytest.raises(WebUiRoutesDisabledError, match="needs allow_web_ui_routes"):
        request_arguments(_config(), _web_ui_operation())


@pytest.mark.parametrize("flag", [False, True])
def test_other_operations_do_not_need_the_flag(flag: bool) -> None:
    config = _config_with(allow_web_ui_routes=flag)
    operation = Operation(method="POST", path="/a", parse=parse_ok)

    check_web_ui(config, operation)

    assert request_arguments(config, operation)["headers"] == {}


def test_refusal_shows_neither_the_host_nor_the_operation() -> None:
    config = _config_with(host="user-hunter2.invalid", username="user", password="pw")
    operation = Operation(
        method="POST",
        path="/api/v1/hunter2",
        parse=parse_ok,
        query={"key": "hunter2"},
        web_ui_header="X-Awtrix-Hunter2",
        headers={"X-Other": "hunter2"},
    )

    with pytest.raises(WebUiRoutesDisabledError) as caught:
        request_arguments(config, operation)

    error: BaseException | None = caught.value
    while error is not None:
        assert "hunter2" not in f"{error!s} {error!r} {error.args}".lower()
        assert "x-" not in str(error).lower()
        error = error.__cause__ or error.__context__


def test_web_ui_operation_sends_the_marker_and_the_origin() -> None:
    config = _config_with(host="Clock.Invalid:8080", allow_web_ui_routes=True)

    arguments = request_arguments(config, _web_ui_operation(headers={"X-Other": "a"}))

    assert arguments["headers"] == {
        "X-Other": "a",
        "X-Awtrix-Header": "1",
        "Origin": "http://clock.invalid:8080",
    }


def test_web_ui_headers_are_not_added_to_the_operation() -> None:
    config = _config_with(allow_web_ui_routes=True)
    operation = _web_ui_operation()

    first = request_arguments(config, operation)
    second = request_arguments(config, operation)

    assert first["headers"] == second["headers"]
    assert dict(operation.headers) == {}


def test_web_ui_operation_keeps_the_credentials() -> None:
    config = _config_with(allow_web_ui_routes=True, username="a", password="b")

    arguments = request_arguments(config, _web_ui_operation())

    assert _authorization(arguments["auth"]) == _basic("a", "b")
    assert set(arguments["headers"]) == {"X-Awtrix-Header", "Origin"}


@pytest.mark.parametrize(
    "name", ["Origin", "origin", "ORIGIN", "x-awtrix-header", "X-AWTRIX-HEADER"]
)
def test_headers_of_the_operation_must_not_hold_the_web_ui_headers(name: str) -> None:
    config = _config_with(allow_web_ui_routes=True)
    operation = _web_ui_operation(headers={name: "hunter2"})

    with pytest.raises(ValueError, match="must not hold the web UI headers") as caught:
        request_arguments(config, operation)

    assert type(caught.value) is ValueError
    assert "hunter2" not in str(caught.value)
    assert name not in str(caught.value)


@pytest.mark.parametrize("name", ["Origin", "origin", "ORIGIN"])
def test_the_marker_header_must_not_be_the_origin(name: str) -> None:
    config = _config_with(allow_web_ui_routes=True)
    operation = Operation(method="POST", path="/a", parse=parse_ok)
    # An operation cannot be built with it, so the check of the transport is
    # reached only by an operation that was changed after its construction.
    object.__setattr__(operation, "web_ui_header", name)

    with pytest.raises(ValueError, match="must not be Origin") as caught:
        request_arguments(config, operation)

    assert type(caught.value) is ValueError
    assert str(caught.value) == "the marker header of the operation must not be Origin"


def test_other_operations_may_set_their_own_headers() -> None:
    config = _config_with(allow_web_ui_routes=True)
    operation = Operation(
        method="GET", path="/a", parse=parse_ok, headers={"Origin": "http://a"}
    )

    assert request_arguments(config, operation)["headers"] == {"Origin": "http://a"}


@pytest.mark.parametrize("flag", [1, 0, "yes", "", None, [True]])
def test_flag_that_is_not_a_bool_is_rejected(flag: Any) -> None:
    with pytest.raises(TypeError, match="allow_web_ui_routes must be a bool"):
        _config_with(allow_web_ui_routes=flag)


@pytest.mark.parametrize("flag", [1, "yes", object()])
def test_gate_does_not_accept_a_truthy_flag(flag: Any) -> None:
    config = replace(_config_with(), allow_web_ui_routes=flag)

    with pytest.raises(WebUiRoutesDisabledError):
        check_web_ui(config, _web_ui_operation())


def _upload(**options: Any) -> Operation[None]:
    files = (FilePart("file", "a.mp3", b"data", "audio/mpeg"),)
    return Operation(method="POST", path="/a", parse=parse_ok, files=files, **options)


def test_arguments_of_a_multipart_request() -> None:
    arguments = request_arguments(_config(), _upload())

    content = arguments["content"]
    assert content is not None
    boundary = arguments["headers"]["Content-Type"].partition("boundary=")[2]
    assert arguments["headers"] == {
        "Content-Type": f"multipart/form-data; boundary={boundary}"
    }
    assert content.startswith(f"--{boundary}\r\n".encode())
    assert content.endswith(f"\r\n--{boundary}--\r\n".encode())


def test_two_multipart_requests_use_different_boundaries() -> None:
    first = request_arguments(_config(), _upload())["headers"]
    second = request_arguments(_config(), _upload())["headers"]

    assert first != second


def test_a_multipart_request_uses_the_upload_timeout() -> None:
    assert request_arguments(_config(), _upload())["timeout"] == 120.0


def test_the_timeout_of_an_operation_replaces_the_upload_timeout() -> None:
    assert request_arguments(_config(), _upload(timeout=3.0))["timeout"] == 3.0


def test_other_requests_do_not_use_the_upload_timeout() -> None:
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body={})

    assert request_arguments(_config(), operation)["timeout"] == 10.0


def test_a_content_type_header_of_the_operation_is_replaced_for_files() -> None:
    arguments = request_arguments(
        _config(), _upload(headers={"Content-Type": "text/plain", "X-Key": "1"})
    )

    headers = arguments["headers"]
    assert sorted(headers) == ["Content-Type", "X-Key"]
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=")


def test_a_file_name_that_cannot_be_sent_is_not_shown() -> None:
    files = (FilePart("file", "hunter2\r\n.mp3", b"x"),)
    operation = Operation(method="POST", path="/a", parse=parse_ok, files=files)

    _assert_cannot_be_built(operation, "file name of a file part cannot be sent")


@pytest.mark.parametrize(
    ("header", "delay"),
    [
        (None, 2.0),
        ("2", 2.0),
        ("0", 0.0),
        ("1", 1.0),
        (" 7 ", 7.0),
        ("30", 30.0),
        ("31", 30.0),
        ("9" * 5000, 30.0),
        ("", 2.0),
        ("-1", 2.0),
        ("1.5", 2.0),
        ("soon", 2.0),
        ("²", 2.0),
        ("٣", 2.0),
        ("Fri, 31 Dec 1999 23:59:59 GMT", 2.0),
    ],
)
def test_busy_clock_is_asked_again(header: str | None, delay: float) -> None:
    headers = {} if header is None else {"Retry-After": header}

    assert retry_delay(_config(), 0, 503, headers, _BUSY) == delay


@pytest.mark.parametrize(
    ("max_retries", "retries", "again"),
    [(3, 0, True), (3, 2, True), (3, 3, False), (3, 4, False), (0, 0, False)],
)
def test_number_of_retries_is_limited(
    max_retries: int, retries: int, again: bool
) -> None:
    config = _config(max_retries=max_retries)

    delay = retry_delay(config, retries, 503, {}, _BUSY)

    assert (delay is not None) is again


@pytest.mark.parametrize(
    ("status", "content"),
    [
        (200, _BUSY),
        (409, _BUSY),
        (429, _BUSY),
        (500, _BUSY),
        (507, _BUSY),
        (503, b""),
        (503, b"<html></html>"),
        (503, b'{"error":{"code":"unavailable"}}'),
        (503, b'{"error":{"message":"serviceBusy"}}'),
    ],
)
def test_other_answers_are_final(status: int, content: bytes) -> None:
    headers = {"Retry-After": "1"}

    assert retry_delay(_config(), 0, status, headers, content) is None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectTimeout, RequestTimeout),
        (httpx.ReadTimeout, RequestTimeout),
        (httpx.WriteTimeout, RequestTimeout),
        (httpx.PoolTimeout, RequestTimeout),
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadError, ConnectionFailed),
        (httpx.WriteError, ConnectionFailed),
        (httpx.CloseError, ConnectionFailed),
        (httpx.RemoteProtocolError, ConnectionFailed),
        (httpx.LocalProtocolError, ConnectionFailed),
        (httpx.ProxyError, ConnectionFailed),
        (httpx.UnsupportedProtocol, ConnectionFailed),
        (httpx.TooManyRedirects, ConnectionFailed),
        (httpx.DecodingError, InvalidResponseError),
    ],
)
def test_failed_request_is_mapped(
    error: type[httpx.RequestError], expected: type[AwtrixError]
) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)
    request = httpx.Request("GET", "http://clock.invalid/a")

    failure = request_failure(operation, error("some reason", request=request))

    assert type(failure) is expected
    assert str(failure).startswith(f"GET /a failed ({error.__name__}): ")
    cause = failure.__cause__
    assert type(cause) is error
    assert cause.__cause__ is None
    assert cause.__context__ is None
    with pytest.raises(RuntimeError, match="request property has not been set"):
        _ = cause.request


class _OwnError(httpx.ConnectError):
    """An error of a transport that cannot be created from a text alone."""

    def __init__(self, message: str, *, attempt: int, request: httpx.Request) -> None:
        super().__init__(message, request=request)


class _OwnSubError(_OwnError):
    pass


class _OwnCopyableError(httpx.ReadTimeout):
    pass


@pytest.mark.parametrize(
    ("error", "cause", "expected"),
    [
        (_OwnError, httpx.ConnectError, ConnectionFailed),
        (_OwnSubError, httpx.ConnectError, ConnectionFailed),
        (_OwnCopyableError, _OwnCopyableError, RequestTimeout),
    ],
)
def test_error_of_another_transport_is_copied(
    error: type[httpx.RequestError],
    cause: type[httpx.RequestError],
    expected: type[AwtrixError],
) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)
    request = httpx.Request("GET", "http://clock.invalid/a")
    if issubclass(error, _OwnError):
        original: httpx.RequestError = error("refused", attempt=1, request=request)
    else:
        original = error("refused", request=request)

    failure = request_failure(operation, original)

    assert type(failure) is expected
    assert str(failure) == f"GET /a failed ({error.__name__}): refused"
    assert type(failure.__cause__) is cause
    assert failure.__cause__.__context__ is None
    with pytest.raises(RuntimeError, match="request property has not been set"):
        _ = failure.__cause__.request


def test_cookie_jar_stays_empty() -> None:
    jar = no_cookies()
    request = httpx.Request("GET", "http://clock.invalid/a")
    response = httpx.Response(200, headers={"Set-Cookie": "a=b"}, request=request)

    httpx.Cookies(jar).extract_cookies(response)

    assert list(jar) == []


@pytest.mark.parametrize("name", ["Location", "location", "LOCATION"])
def test_target_of_a_redirect_is_removed(name: str) -> None:
    response = httpx.Response(302, headers={name: "http://xn--zz/", "X-Other": "1"})

    drop_location(response)

    assert not response.has_redirect_location
    assert response.headers == {"X-Other": "1"}


def test_answer_without_a_redirect_target_is_left_alone() -> None:
    response = httpx.Response(200, headers={"X-Other": "1"})

    drop_location(response)

    assert response.headers == {"X-Other": "1"}


def test_failure_without_a_reason() -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    failure = request_failure(operation, httpx.ReadError(""))

    assert str(failure) == "GET /a failed (ReadError)"


def test_reason_of_a_failed_request_is_kept() -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    failure = request_failure(operation, httpx.ConnectError("connection refused"))

    assert str(failure) == "GET /a failed (ConnectError): connection refused"
    assert str(failure.__cause__) == "connection refused"


@pytest.mark.parametrize("error", [httpx.RemoteProtocolError, httpx.LocalProtocolError])
def test_text_of_a_protocol_error_is_dropped(
    error: type[httpx.RequestError],
) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    failure = request_failure(operation, error("illegal line: b'hunter2'"))

    assert "hunter2" not in str(failure)
    assert "hunter2" not in str(failure.__cause__)
    assert "not valid HTTP" in str(failure)
