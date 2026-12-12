"""Tests for what the safe transport does with the scripts of a clock.

Nothing here opens a socket.
"""

import httpx
import pytest

from tests.hardware.transport import (
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    check_request,
)

_HOST = "http://clock.invalid"
_SECRET = "SECRET-SCRIPT-7731"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b"class A\nend\nreturn A()\n"]
_SCRIPT_PATHS = [
    "/api/v1/apps/script",
    "/api/v1/apps/script/",
    "/api/v1/apps/script/clock",
    f"/api/v1/apps/script/{_SECRET}",
    "/api/v1/apps/script/awtrixng-hw-clock",
    "/api/v1/apps/script/clock?x=1",
    "/api/v1/apps/script/clock/sounds",
    "/api/v1/apps/script-update",
    "/api/v1/apps/script-update/",
    "/api/v1/apps/script-update/clock",
    f"/api/v1/apps/script-update/{_SECRET}",
    "/api/v1/apps/script-update/awtrixng-hw-clock",
]
_SPELLINGS = [
    "/API/V1/Apps/Script/clock",
    "/api/v1/apps/SCRIPT/clock",
    "/api/v1/apps/Script-Update/clock",
    "/api/v1/apps/%73cript/clock",
    # U+017F, the long s, which case folding turns into an s.
    "/api/v1/apps/%C5%BFcript/clock",
    "/api/v1/apps/%C5%BFcript-update/clock",
    "/api/v1/apps/script%2Fclock",
    "/api/v1/apps/script-%75pdate/clock",
    "/api/v1/apps/%2573cript/clock",
    "/api/v1//apps/script/clock",
    "/api/v1/apps//script/clock",
    "/api/v1/apps/./script/clock",
    "/api/v1/apps/x/../script/clock",
    "/api/v1/apps/script//clock",
    "/api/v1/apps/script/clock/",
    "/api/v1/apps/script/../script/clock",
    "/api/v1/apps%2fscript/clock",
]
_REASON = "the scripts are never read or changed"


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
@pytest.mark.parametrize("path", _SCRIPT_PATHS)
def test_every_request_under_the_scripts_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_a_path_under_the_scripts_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(
            "GET",
            "/api/v1/apps/script/clock",
            writes=writes,
            headers={header: "PUT"},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_SCRIPT_PATHS, *_SPELLINGS])
def test_no_refusal_under_the_scripts_shows_the_path_or_a_name(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, path.replace("clock", _SECRET), writes=writes, content=b"x")

    assert _SECRET not in str(error.value)
    assert "/" not in str(error.value)
    assert "script" not in str(error.value).replace("scripts", "")


# What the guard says to a read of a path that is near the scripts but not below
# them: None if the path passes, otherwise the reason of the refusal. None of these
# is refused by the rule of the scripts.
_NEAR_THE_SCRIPTS = {
    "/api/v1/apps": None,
    "/api/v1/apps/awtrixng-hw-test": "not a route to use",
    "/api/v1/apps/active": "not a route to use",
    "/api/v1/apps/Time/config": "not a route to use",
    "/api/v1/apps/scripts": "it cannot be undone",
}


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(("path", "reason"), _NEAR_THE_SCRIPTS.items())
def test_the_routes_of_the_apps_are_not_caught_by_the_rule(
    path: str, reason: str | None, writes: bool
) -> None:
    if reason is None:
        _check("GET", path, writes=writes)
        return
    with pytest.raises(RefusedRequestError, match=reason) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_source_of_a_script_is_decided_on_by_a_rule_of_its_own() -> None:
    assert "F53" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_a_script_route_that_is_made_reversible_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    monkeypatch.setattr(
        transport,
        "_WRITE_ROUTES",
        (("PUT", transport._template_pattern("/api/v1/apps/script/{name}"), "F54"),),
    )

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("PUT", "/api/v1/apps/script/awtrixng-hw-x", writes=True, content=b"x")
