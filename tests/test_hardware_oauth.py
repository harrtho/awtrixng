"""Tests for what the safe transport does with the script sign-ins.

Nothing here opens a socket.
"""

import httpx
import pytest

from tests.hardware import transport
from tests.hardware.transport import RefusedRequestError, check_request

_HOST = "http://clock.invalid"
_MARK = "JUNK-VALUE-OAUTH"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [
    None,
    b"",
    b"{}",
    b'{"clientId":"x","clientSecret":"y","clearSecret":true}',
    b'{"code":"x","state":"y"}',
    b"--boundary\r\nContent-Disposition: form-data\r\n",
]
_PATHS = [
    "/api/v1/oauth",
    "/api/v1/oauth/",
    "/api/v1/oauth/name",
    "/api/v1/oauth/name/",
    "/api/v1/oauth/name/start",
    "/api/v1/oauth/name/code",
    "/api/v1/oauth/name/other",
    "/api/v1/oauth/name/start/deeper",
    "/api/v1/oauth?x=1",
    "/api/v1/oauth/name?x=1",
    "/api/v1/oauth/name/start?x=1",
    "/api/v1/oauth/name/code?code=1&state=2",
    "/api/v1/oauth/?x=1",
]
_SPELLINGS = [
    "/API/V1/OAuth",
    "/api/v1/OAUTH/Name/Start",
    "/api/v1/%6fauth",
    "/api/v1/o%61uth/name",
    "/api/v1/oauth/%6eame/%73tart",
    "/api/v1/%256fauth",
    "/api/v1/%25%36fauth",
    "/api/v1//oauth",
    "//api/v1/oauth",
    "/api/v1/./oauth",
    "/api/v1/x/../oauth",
    "/api/v1/oauth/.",
    "/api/v1/oauth/name/..",
    "/api/v1/oauth//",
    "/api/v1%2foauth",
    "/api/v1/oauth%2fname%2fstart",
    "/api/v1/oauth?%78=1",
    "/api/v1/oauth/name?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/oauth;a=b",
    "/api/v1/oauth.",
    "/api/v1/oauth%20",
    "/api/v1/oauth%2e",
    "/api/v1/oauthx",
    "/api/v1/oauth-2",
    "/api/v1/oauth/x/start",
]
_PATH = "/api/v1/oauth"
_REASON = "the script sign-ins are never read or changed"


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
def test_every_request_to_the_script_sign_ins_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_script_sign_ins_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("path", [_PATH, f"{_PATH}/name", f"{_PATH}/name/start"])
def test_a_read_with_an_override_header_is_refused_as_well(
    path: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", path, writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", f"{_PATH}/name", b'{"clientId":"id","clientSecret":"s"}'),
        ("POST", f"{_PATH}/name", b'{"clearSecret":true}'),
        ("POST", f"{_PATH}/name/start", b"{}"),
        ("POST", f"{_PATH}/name/code", b'{"code":"c","state":"s"}'),
        ("DELETE", f"{_PATH}/name", b""),
    ],
)
def test_no_change_of_a_sign_in_is_let_by(
    method: str, path: str, body: bytes, writes: bool
) -> None:
    headers = {"Content-Type": "application/json"}

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=body, headers=headers)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_script_sign_ins_shows_the_path_the_query_or_the_body(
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


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/x/oauth",
        "/api/v1/oaut",
        "/api/v1/auth",
        "/api/v1/o-auth",
    ],
)
def test_the_paths_near_the_script_sign_ins_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_script_sign_ins_are_refused_if_they_were_routes_that_are_read(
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


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("suffix", ["", "/start", "/code"])
def test_the_script_sign_ins_are_refused_if_they_were_routes_that_change(
    method: str, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pattern = transport._template_pattern(f"{_PATH}/{{name}}{suffix}", any_name=True)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", ((method, pattern, "F90"),))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, f"{_PATH}/name{suffix}", writes=True, content=b"{}")
