"""Tests for what the safe transport does with the scripts of a clock.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.answers import LINUX_CAPABILITIES
from tests.hardware.transport import (
    NEVER_READ_FEATURES,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)
from tests.routes import ROUTES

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


def test_the_routes_of_the_scripts_are_decided_on() -> None:
    by_feature = {route.feature: route for route in ROUTES if "/script/" in route.path}

    assert sorted(by_feature) == ["F53", "F54", "F60", "F61", "F62", "F63"]
    assert {"F54", "F61", "F62", "F63"} <= REFUSED_FEATURES
    assert not {"F54", "F61", "F62", "F63"} & REVERSIBLE_FEATURES
    assert not {"F53", "F60"} & (REFUSED_FEATURES | REVERSIBLE_FEATURES)


def test_the_update_of_a_script_is_decided_on() -> None:
    (route,) = (route for route in ROUTES if "/script-update/" in route.path)

    assert route.feature == "F55"
    assert "F55" in REFUSED_FEATURES
    assert "F55" not in REVERSIBLE_FEATURES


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


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Fails the test if it is used."""

    def __init__(self) -> None:
        self.calls = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")


@pytest.mark.parametrize("writes", [False, True])
def test_no_script_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _NeverCalled()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            client.scripts.source(_SECRET)
        with pytest.raises(RefusedRequestError, match=_REASON):
            client.scripts.install("awtrixng-hw-clock", f"-- {_SECRET}\n")
        with pytest.raises(RefusedRequestError, match=_REASON):
            client.scripts.install("clock", "return nil")

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
async def test_no_script_call_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.source(_SECRET)
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.install("awtrixng-hw-clock", f"-- {_SECRET}\n")
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.install("clock", "return nil")

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_script_call_shows_neither_the_name_nor_the_source(
    writes: bool,
) -> None:
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError) as read:
            client.scripts.source(_SECRET)
        with pytest.raises(RefusedRequestError) as write:
            client.scripts.install(_SECRET, f"-- {_SECRET}")

    for error in (read.value, write.value):
        assert _SECRET not in str(error)
        assert "/" not in str(error)


def test_the_update_of_a_script_that_is_made_reversible_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    monkeypatch.setattr(
        transport,
        "_WRITE_ROUTES",
        (
            (
                "PUT",
                transport._template_pattern("/api/v1/apps/script-update/{name}"),
                "F55",
            ),
        ),
    )

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(
            "PUT",
            "/api/v1/apps/script-update/awtrixng-hw-x",
            writes=True,
            content=b"{}",
        )


class _CapabilitiesOnly(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities, which a clock reads first, and fails on the rest."""

    def __init__(self) -> None:
        self.capabilities = 0
        self.others = 0

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/capabilities":
            self.capabilities += 1
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        self.others += 1
        raise AssertionError("a refused request reached the transport")

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_update_of_a_script_reaches_the_transport_below(writes: bool) -> None:
    inner = _CapabilitiesOnly()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            client.scripts.update("clock", "return nil", expected_source=None)
        with pytest.raises(RefusedRequestError, match=_REASON):
            client.scripts.update(
                "awtrixng-hw-clock", f"-- {_SECRET}\n", expected_source=_SECRET
            )

    # Only the read of the capabilities, which comes first and is no script route.
    assert inner.others == 0
    assert inner.capabilities == 1


@pytest.mark.parametrize("writes", [False, True])
async def test_no_update_of_a_script_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _CapabilitiesOnly()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.update("clock", "return nil", expected_source=None)
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.update(
                "awtrixng-hw-clock", f"-- {_SECRET}\n", expected_source=_SECRET
            )

    assert inner.others == 0
    assert inner.capabilities == 1


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_an_update_shows_neither_the_name_nor_a_source(
    writes: bool,
) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_CapabilitiesOnly(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as raised,
    ):
        client.scripts.update(_SECRET, f"-- {_SECRET}", expected_source=f"-- {_SECRET}")

    assert _SECRET not in str(raised.value)
    assert "/" not in str(raised.value)


# The settings of a script, at one segment below the apps.

_CONFIG_REASON = "the settings of the scripts are never read or changed"
_CONFIG_PATHS = [
    "/api/v1/apps/clock/config",
    f"/api/v1/apps/{_SECRET}/config",
    "/api/v1/apps/awtrixng-hw-clock/config",
    "/api/v1/apps/Time/config",
    "/api/v1/apps/builtin/config",
    "/api/v1/apps/clock/config?x=1",
    "/api/v1/apps/clock/config/",
]
_CONFIG_SPELLINGS = [
    "/API/V1/Apps/Clock/Config",
    "/api/v1/apps/clock/CONFIG",
    "/api/v1/apps/clock/%63onfig",
    "/api/v1/apps/clock%2Fconfig",
    "/api/v1/apps/clock/%2563onfig",
    "/api/v1//apps/clock/config",
    "/api/v1/apps//clock/config",
    "/api/v1/apps/clock//config",
    "/api/v1/apps/./clock/config",
    "/api/v1/apps/clock/./config",
    "/api/v1/apps/x/../clock/config",
    "/api/v1/apps/clock/x/../config",
    "/api/v1/apps/clock/config/../config",
    "/api/v1/apps%2fclock/config",
    "/api/v1/apps/awtrixng-hw-clock/CONFIG/",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _CONFIG_PATHS)
def test_every_request_to_the_settings_of_a_script_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "PATCH", "PUT"])
@pytest.mark.parametrize("path", _CONFIG_SPELLINGS)
def test_every_spelling_of_the_settings_of_a_script_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
        _check(method, path, writes=writes, content=b'{"who":"x"}')


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_CONFIG_PATHS, *_CONFIG_SPELLINGS])
def test_no_refusal_of_the_settings_shows_the_path_or_a_name(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, path.replace("clock", _SECRET), writes=writes, content=b"x")

    assert _SECRET not in str(error.value)
    assert "/" not in str(error.value)
    assert "config" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_of_the_settings_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
        _check(
            "GET",
            "/api/v1/apps/clock/config",
            writes=writes,
            headers={header: "PATCH"},
        )


# The settings of a built-in app have two segments below the apps, and what the
# guard said to them before is unchanged: they may be read, and never changed.
_BUILTIN_READS = [
    "/api/v1/apps/builtin/Time/config",
    "/api/v1/apps/builtin/date/config",
    "/api/v1/apps/builtin/awtrixng-hw-x/config",
    "/API/V1/APPS/BUILTIN/TIME/CONFIG",
    "/api/v1/apps/builtin/time/%63onfig",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _BUILTIN_READS)
def test_the_settings_of_a_built_in_app_may_still_be_read(
    path: str, writes: bool
) -> None:
    _check("GET", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _BUILTIN_READS)
def test_the_settings_of_a_built_in_app_are_still_never_changed(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=r"not a route to use|only reading"):
        _check("PATCH", path, writes=writes, content=b'{"timeMode":1}')


def test_the_routes_of_the_settings_of_a_script_are_decided_on() -> None:
    by_feature = {
        route.feature: route
        for route in ROUTES
        if route.path == "/api/v1/apps/{name}/config"
    }

    assert sorted(by_feature) == ["F56", "F57"]
    assert by_feature["F56"].method == "GET"
    assert by_feature["F57"].method == "PATCH"
    assert "F57" in REFUSED_FEATURES
    assert "F57" not in REVERSIBLE_FEATURES
    assert "F56" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_the_read_of_the_settings_is_not_one_of_the_routes_that_are_read() -> None:
    from tests.hardware import transport

    assert not any(
        pattern.fullmatch("/api/v1/apps/awtrixng-hw-x/config")
        for pattern in transport._READ_ROUTES
    )


def test_a_settings_route_that_is_made_reversible_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    pattern = transport._template_pattern("/api/v1/apps/{name}/config")
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("PATCH", pattern, "F57"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))

    with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
        _check("PATCH", "/api/v1/apps/awtrixng-hw-x/config", writes=True, content=b"{}")
    with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
        _check("GET", "/api/v1/apps/awtrixng-hw-x/config", writes=False)


@pytest.mark.parametrize("writes", [False, True])
def test_no_call_for_the_settings_of_a_script_reaches_the_transport_below(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            client.scripts.config("clock")
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            client.scripts.config("awtrixng-hw-clock")
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            client.scripts.update_config("clock", {"who": _SECRET})
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            client.scripts.update_config("awtrixng-hw-clock", {"who": "x"})

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
async def test_no_call_for_the_settings_reaches_the_transport_below_with_async(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            await client.scripts.config("clock")
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            await client.scripts.config("awtrixng-hw-clock")
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            await client.scripts.update_config("clock", {"who": _SECRET})
        with pytest.raises(RefusedRequestError, match=_CONFIG_REASON):
            await client.scripts.update_config("awtrixng-hw-clock", {"who": "x"})

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_settings_call_shows_neither_the_name_nor_a_value(
    writes: bool,
) -> None:
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError) as read:
            client.scripts.config(_SECRET)
        with pytest.raises(RefusedRequestError) as write:
            client.scripts.update_config(_SECRET, {"who": _SECRET})

    for error in (read.value, write.value):
        assert _SECRET not in str(error)
        assert "/" not in str(error)


# The data of a script, at any depth below the apps, and what scripts share.

_DATA_REASON = "the data of the scripts is never read or changed"
_DATA_PATHS = [
    "/api/v1/apps/clock/data",
    f"/api/v1/apps/{_SECRET}/data",
    "/api/v1/apps/awtrixng-hw-clock/data",
    "/api/v1/apps/Time/data",
    "/api/v1/apps/builtin/data",
    "/api/v1/apps/data/data",
    "/api/v1/apps/clock/data?x=1",
    "/api/v1/apps/clock/data/",
    "/api/v1/apps/builtin/Time/data",
    "/api/v1/apps/a/b/c/data",
]
_DATA_SPELLINGS = [
    "/API/V1/Apps/Clock/Data",
    "/api/v1/apps/clock/DATA",
    "/api/v1/apps/clock/%64ata",
    "/api/v1/apps/clock%2Fdata",
    "/api/v1/apps/clock/%2564ata",
    "/api/v1//apps/clock/data",
    "/api/v1/apps//clock/data",
    "/api/v1/apps/clock//data",
    "/api/v1/apps/./clock/data",
    "/api/v1/apps/clock/./data",
    "/api/v1/apps/x/../clock/data",
    "/api/v1/apps/clock/x/../data",
    "/api/v1/apps/clock/data/../data",
    "/api/v1/apps%2fclock/data",
    "/api/v1/apps/awtrixng-hw-clock/DATA/",
]
_SHARED_REASON = "the values that the scripts share are never read or changed"
_SHARED_PATHS = [
    "/api/v1/scripts",
    "/api/v1/scripts/",
    "/api/v1/scripts/shared",
    "/api/v1/scripts/shared/",
    "/api/v1/scripts/shared?x=1",
    "/api/v1/scripts/other",
    "/api/v1/scripts/shared/awtrixng-hw-clock",
    f"/api/v1/scripts/{_SECRET}",
]
_SHARED_SPELLINGS = [
    "/API/V1/Scripts/Shared",
    "/api/v1/%73cripts/shared",
    "/api/v1/scripts/%73hared",
    "/api/v1/%C5%BFcripts/shared",
    "/api/v1//scripts/shared",
    "/api/v1/scripts//shared",
    "/api/v1/./scripts/shared",
    "/api/v1/x/../scripts/shared",
    "/api/v1/scripts/./shared",
    "/api/v1/scripts%2Fshared",
    "/api/v1/%2573cripts/shared",
    "/api/v1/scripts/shared/../shared",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _DATA_PATHS)
def test_every_request_to_the_data_of_a_script_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_DATA_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "PATCH", "PUT"])
@pytest.mark.parametrize("path", _DATA_SPELLINGS)
def test_every_spelling_of_the_data_of_a_script_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_DATA_REASON):
        _check(method, path, writes=writes, content=b'{"unl":7}')


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_DATA_PATHS, *_DATA_SPELLINGS])
def test_no_refusal_of_the_data_shows_the_path_or_a_name(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, path.replace("clock", _SECRET), writes=writes, content=b"x")

    assert _SECRET not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_of_the_data_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_DATA_REASON):
        _check(
            "GET",
            "/api/v1/apps/clock/data",
            writes=writes,
            headers={header: "PATCH"},
        )


# What the guard says to a path that is near the data but is not it: none of these
# is refused by the rule of the data.
_NEAR_THE_DATA = {
    "/api/v1/apps/data": "not a route to use",
    "/api/v1/apps/clock/datax": "not a route to use",
    "/api/v1/apps/clock/xdata": "not a route to use",
    "/api/v1/apps/clock/data-x": "not a route to use",
    "/api/v1/apps/clock/data/x": "not a route to use",
    "/api/v1/apps/data/x": "not a route to use",
    "/api/v1/data": "not a route to use",
    "/api/v1/apps/awtrixng-hw-test": "not a route to use",
}


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(("path", "reason"), _NEAR_THE_DATA.items())
def test_the_paths_near_the_data_keep_their_own_refusal(
    path: str, reason: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=reason) as error:
        _check("GET", path, writes=writes)

    assert _DATA_REASON not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _SHARED_PATHS)
def test_every_request_under_the_scripts_path_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "PATCH", "PUT"])
@pytest.mark.parametrize("path", _SHARED_SPELLINGS)
def test_every_spelling_of_the_shared_values_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_SHARED_PATHS, *_SHARED_SPELLINGS])
def test_no_refusal_of_the_shared_values_shows_the_path_or_a_name(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, path, writes=writes, content=b"x")

    assert _SECRET not in str(error.value)
    assert "/" not in str(error.value)
    assert "cannot be undone" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_of_the_shared_values_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
        _check(
            "GET",
            "/api/v1/scripts/shared",
            writes=writes,
            headers={header: "PUT"},
        )


# What the guard says to a path that is near the scripts path: it keeps the reason
# that it had.
_NEAR_THE_SCRIPTS_PATH = {
    "/api/v1/scriptsx/shared": "it cannot be undone",
    "/api/v1/script/shared": "it cannot be undone",
    "/api/v1/xscripts": "it cannot be undone",
    "/api/v1/apps/scripts": "it cannot be undone",
    "/api/v1/shared": "not a route to use",
    "/api/v1/apps/shared": "not a route to use",
}


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(("path", "reason"), _NEAR_THE_SCRIPTS_PATH.items())
def test_the_paths_near_the_scripts_path_keep_their_own_refusal(
    path: str, reason: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=reason) as error:
        _check("GET", path, writes=writes)

    assert _SHARED_REASON not in str(error.value)


def test_the_routes_of_the_data_and_the_shared_values_are_decided_on() -> None:
    by_feature = {route.feature: route for route in ROUTES}

    assert (by_feature["F58"].method, by_feature["F58"].path) == (
        "GET",
        "/api/v1/apps/{name}/data",
    )
    assert (by_feature["F59"].method, by_feature["F59"].path) == (
        "PATCH",
        "/api/v1/apps/{name}/data",
    )
    assert (by_feature["F64"].method, by_feature["F64"].path) == (
        "GET",
        "/api/v1/scripts/shared",
    )
    assert "F59" in REFUSED_FEATURES
    assert "F59" not in REVERSIBLE_FEATURES
    assert NEVER_READ_FEATURES == {
        "F08",
        "F56",
        "F58",
        "F60",
        "F64",
        "F65",
        "F67",
        "F70",
        "F72",
        "F77",
        "F80",
        "F83",
        "F86",
        "F88",
        "F89",
        "F94",
        "F95",
    }
    assert not {"F58", "F64"} & (REFUSED_FEATURES | REVERSIBLE_FEATURES)


def test_the_data_and_the_shared_values_are_not_among_the_routes_that_are_read() -> (
    None
):
    from tests.hardware import transport

    for path in (
        "/api/v1/apps/awtrixng-hw-x/data",
        "/api/v1/scripts/shared",
    ):
        assert not any(pattern.fullmatch(path) for pattern in transport._READ_ROUTES), (
            path
        )


def test_a_data_route_that_is_made_reversible_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    pattern = transport._template_pattern("/api/v1/apps/{name}/data")
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("PATCH", pattern, "F59"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))

    with pytest.raises(RefusedRequestError, match=_DATA_REASON):
        _check("PATCH", "/api/v1/apps/awtrixng-hw-x/data", writes=True, content=b"{}")
    with pytest.raises(RefusedRequestError, match=_DATA_REASON):
        _check("GET", "/api/v1/apps/awtrixng-hw-x/data", writes=False)


def test_the_shared_values_made_a_read_route_are_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    pattern = transport._template_pattern("/api/v1/scripts/shared")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))

    with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
        _check("GET", "/api/v1/scripts/shared", writes=False)
    with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
        _check("GET", "/api/v1/scripts/shared", writes=True)


@pytest.mark.parametrize("writes", [False, True])
def test_no_call_for_the_data_or_the_shared_values_reaches_the_transport_below(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            client.scripts.data("clock")
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            client.scripts.data("awtrixng-hw-clock")
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            client.scripts.update_data("clock", {"unl": _SECRET})
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            client.scripts.update_data("awtrixng-hw-clock", {"unl": 7})
        with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
            client.scripts.shared()

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
async def test_no_call_for_the_data_or_the_shared_values_reaches_the_transport_with_async(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            await client.scripts.data("clock")
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            await client.scripts.data("awtrixng-hw-clock")
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            await client.scripts.update_data("clock", {"unl": _SECRET})
        with pytest.raises(RefusedRequestError, match=_DATA_REASON):
            await client.scripts.update_data("awtrixng-hw-clock", {"unl": 7})
        with pytest.raises(RefusedRequestError, match=_SHARED_REASON):
            await client.scripts.shared()

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_data_call_shows_neither_the_name_nor_a_value(
    writes: bool,
) -> None:
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError) as read:
            client.scripts.data(_SECRET)
        with pytest.raises(RefusedRequestError) as write:
            client.scripts.update_data(_SECRET, {"unl": _SECRET})
        with pytest.raises(RefusedRequestError) as shared:
            client.scripts.shared()

    for error in (read.value, write.value, shared.value):
        assert _SECRET not in str(error)
        assert "/" not in str(error)
