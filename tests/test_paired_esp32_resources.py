"""Tests that a paired ESP32 clock is refused the sign-ins and the API keys.

A clock paired with a script host reports the modules of the script host in its
capabilities, the flags ``oauth`` and ``secret`` included, but has none of their
routes. Both clients must raise ``UnsupportedFeatureError`` after the
capabilities, and send nothing else.
"""

import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from awtrixng import UnsupportedFeatureError
from tests.answers import ESP32_PAIRED_CAPABILITIES, ESP32S3_PAIRED_CAPABILITIES
from tests.clients import Connect, Driver, resolve

_CAPABILITIES = "/api/v1/capabilities"
_SIGN_INS = "the script sign-ins"
_KEYS = "the API keys"
_SECRET = "MARKER-7431-secret"
_CODE = "MARKER-7431-code"
_STATE = "MARKER-7431-state"
_VALUE = "MARKER-7431-value"
_MARKERS = (_SECRET, _CODE, _STATE, _VALUE)

Call = Callable[[Driver], Awaitable[object]]


class _Clock:
    """A handler that answers the capabilities, and 500 for anything else."""

    def __init__(self, capabilities: dict[str, Any]) -> None:
        self.capabilities = capabilities
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        return httpx.Response(500)


async def _oauth_list(clock: Driver) -> object:
    return await resolve(clock.client.oauth.list())


async def _oauth_get(clock: Driver) -> object:
    return await resolve(clock.client.oauth.get("script-a"))


async def _oauth_set_client(clock: Driver) -> object:
    return await resolve(
        clock.client.oauth.set_client(
            "script-a", client_id="client-id", client_secret=SecretStr(_SECRET)
        )
    )


async def _oauth_start(clock: Driver) -> object:
    return await resolve(clock.client.oauth.start("script-a"))


async def _oauth_finish(clock: Driver) -> object:
    return await resolve(
        clock.client.oauth.finish("script-a", code=_CODE, state=_STATE)
    )


async def _oauth_sign_out(clock: Driver) -> object:
    return await resolve(clock.client.oauth.sign_out("script-a"))


async def _secrets_list(clock: Driver) -> object:
    return await resolve(clock.client.secrets.list())


async def _secrets_get(clock: Driver) -> object:
    return await resolve(clock.client.secrets.get("script-a"))


async def _secrets_set(clock: Driver) -> object:
    return await resolve(
        clock.client.secrets.set("script-a", {"api_key": SecretStr(_VALUE)})
    )


async def _secrets_delete(clock: Driver) -> object:
    return await resolve(clock.client.secrets.delete("script-a", "api_key"))


_CALLS = [
    pytest.param(_oauth_list, _SIGN_INS, False, id="oauth.list"),
    pytest.param(_oauth_get, _SIGN_INS, False, id="oauth.get"),
    pytest.param(_oauth_set_client, _SIGN_INS, True, id="oauth.set_client"),
    pytest.param(_oauth_start, _SIGN_INS, True, id="oauth.start"),
    pytest.param(_oauth_finish, _SIGN_INS, True, id="oauth.finish"),
    pytest.param(_oauth_sign_out, _SIGN_INS, True, id="oauth.sign_out"),
    pytest.param(_secrets_list, _KEYS, False, id="secrets.list"),
    pytest.param(_secrets_get, _KEYS, False, id="secrets.get"),
    pytest.param(_secrets_set, _KEYS, True, id="secrets.set"),
    pytest.param(_secrets_delete, _KEYS, True, id="secrets.delete"),
]
_SECRET_CALLS = [
    pytest.param(_oauth_set_client, id="oauth.set_client"),
    pytest.param(_oauth_finish, id="oauth.finish"),
    pytest.param(_secrets_set, id="secrets.set"),
]
_PAIRED = [
    pytest.param(ESP32_PAIRED_CAPABILITIES, "esp32", id="esp32"),
    pytest.param(ESP32S3_PAIRED_CAPABILITIES, "esp32s3", id="esp32s3"),
]
_PAIRED_CAPABILITIES = [pytest.param(param.values[0], id=param.id) for param in _PAIRED]


@pytest.mark.parametrize(("capabilities", "platform"), _PAIRED)
@pytest.mark.parametrize(("call", "feature", "web_ui"), _CALLS)
async def test_a_paired_esp32_clock_is_refused_after_the_capabilities(
    connect: Connect,
    capabilities: dict[str, Any],
    platform: str,
    call: Call,
    feature: str,
    web_ui: bool,
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler, allow_web_ui_routes=web_ui)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await call(clock)

    assert caught.value.feature == feature
    assert caught.value.platform == platform
    assert [(r.method, r.url.path) for r in handler.requests] == [
        ("GET", _CAPABILITIES)
    ]


@pytest.mark.parametrize("capabilities", _PAIRED_CAPABILITIES)
@pytest.mark.parametrize("call", _SECRET_CALLS)
async def test_a_paired_esp32_clock_is_sent_no_secret(
    connect: Connect, capabilities: dict[str, Any], call: Call
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler, allow_web_ui_routes=True)

    # Whatever the call raises, and also if it raises nothing, no request may
    # carry the client secret, the code, the state or the value.
    with contextlib.suppress(Exception):
        await call(clock)

    for request in handler.requests:
        sent = str(request.url).encode() + request.content
        sent += b"".join(name + value for name, value in request.headers.raw)
        for marker in _MARKERS:
            assert marker.encode() not in sent
