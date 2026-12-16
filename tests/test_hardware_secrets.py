"""Tests for what the safe transport does with the API keys of the scripts.

Nothing here opens a socket.
"""

import httpx
import pytest

from tests.hardware import transport
from tests.hardware.transport import RefusedRequestError, check_request

_HOST = "http://clock.invalid"
_MARK = "JUNK-VALUE-SECRET"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [
    None,
    b"",
    b"{}",
    b'{"api_key":"x"}',
    b'{"api_key":"","other":"y"}',
    b"--boundary\r\nContent-Disposition: form-data\r\n",
]
_PATHS = [
    "/api/v1/secrets",
    "/api/v1/secrets/",
    "/api/v1/secrets/name",
    "/api/v1/secrets/name/",
    "/api/v1/secrets/name/api_key",
    "/api/v1/secrets/name/api_key/",
    "/api/v1/secrets/name/api_key/deeper",
    "/api/v1/secrets?x=1",
    "/api/v1/secrets/name?x=1",
    "/api/v1/secrets/name/api_key?x=1",
    "/api/v1/secrets/?x=1",
]
_SPELLINGS = [
    "/API/V1/Secrets",
    "/api/v1/SECRETS/Name/Api_Key",
    "/api/v1/%73ecrets",
    "/api/v1/s%65crets/name",
    "/api/v1/secrets/%6eame/api%5fkey",
    "/api/v1/%2573ecrets",
    "/api/v1/%25%37%33ecrets",
    "/api/v1//secrets",
    "//api/v1/secrets",
    "/api/v1/./secrets",
    "/api/v1/x/../secrets",
    "/api/v1/secrets/.",
    "/api/v1/secrets/name/..",
    "/api/v1/secrets//",
    "/api/v1%2fsecrets",
    "/api/v1/secrets%2fname%2fapi_key",
    "/api/v1/secrets?%78=1",
    "/api/v1/secrets/name?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/secrets;a=b",
    "/api/v1/secrets.",
    "/api/v1/secrets%20",
    "/api/v1/secrets%2e",
    "/api/v1/secretsx",
    "/api/v1/secrets-2",
    "/api/v1/secrets/x/api_key",
    # A backslash, written or encoded, is taken for a slash.
    "/api/v1\\secrets",
    "/api/v1/%5csecrets",
    "/api/v1/secrets%5c",
    "/api/v1/x%5c..%5csecrets",
]
_PATH = "/api/v1/secrets"
_REASON = "the API keys are never read or changed"


def _check(
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _PATHS)
def test_every_request_to_the_api_keys_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_api_keys_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("path", [_PATH, f"{_PATH}/name", f"{_PATH}/name/api_key"])
def test_a_read_with_an_override_header_is_refused_as_well(
    path: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", path, writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", f"{_PATH}/name", b'{"api_key":"junk"}'),
        ("PUT", f"{_PATH}/name", b'{"api_key":""}'),
        ("PUT", f"{_PATH}/name", b"{}"),
        ("DELETE", f"{_PATH}/name/api_key", b""),
    ],
)
def test_no_change_of_an_api_key_is_let_by(
    method: str, path: str, body: bytes, writes: bool
) -> None:
    headers = {"Content-Type": "application/json"}

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=body, headers=headers)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_api_keys_shows_the_path_the_query_or_the_body(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            f"{path}&{_MARK}=1" if "?" in path else path,
            writes=writes,
            content=_MARK.encode(),
        )

    message = str(error.value)
    assert _MARK not in message
    assert "/" not in message
    assert "?" not in message
    assert "v1" not in message
    assert "name" not in message
    assert "api_key" not in message
    assert "secret" not in message.casefold()


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/x/secrets",
        "/api/v1/secret",
        "/api/v1/secre",
        "/api/v1/ecrets",
        "/api/v1/s-ecrets",
    ],
)
def test_the_paths_near_the_api_keys_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_api_keys_are_refused_if_they_were_routes_that_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patterns = tuple(
        transport._template_pattern(path, any_name=True)
        for path in (_PATH, f"{_PATH}/{{name}}")
    )
    monkeypatch.setattr(transport, "_READ_ROUTES", patterns)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        for path in (_PATH, f"{_PATH}/name", f"{_PATH}/name?x=1"):
            with pytest.raises(RefusedRequestError, match=_REASON):
                _check("GET", path, writes=writes)


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("suffix", ["", "/api_key"])
def test_the_api_keys_are_refused_if_they_were_routes_that_change(
    method: str, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pattern = transport._template_pattern(f"{_PATH}/{{name}}{suffix}", any_name=True)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", ((method, pattern, "F96"),))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, f"{_PATH}/name{suffix}", writes=True, content=b"{}")


def test_no_route_of_the_api_keys_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch(_PATH) is None
        assert pattern.fullmatch(f"{_PATH}/name") is None
