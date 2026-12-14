"""Tests of changing the configuration of the system against awtrix-linux.

Every test starts a container of its own from the image of the harness, checks
that it is a program of this computer and removes it afterwards, also if the test
fails. Nothing here writes to the program in ``AWTRIX_LINUX_URL``. The tests
that write carry the comment ``WRITE``, as a convention of this folder. All tests
need the docker command and the image, and are skipped without them.

The tests run through ``tests/integration/run.sh``, which gives the harness its
image and runs them on workers of their own; the container of
``AWTRIX_LINUX_URL`` is not used.

The secrets are made-up marker texts. A test compares what the program holds by
the SHA-256 digest of each secret, so that a failed comparison prints no text of
one. Everything the tests show was observed on
awtrix-linux, not seen on a clock: the pin rules, the keys of the panel and of
the pins, and the answer 403 of the setup mode are not covered, as awtrix-linux
has none of these keys and cannot be put in that mode.
"""

import hashlib
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    InvalidValueError,
    SystemUpdate,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/system"
_NAME = "awtrixng-system-test"
_FAKE = {
    "wifi_pass": "made-up-wifi-text",
    "mqtt_pass": "made-up-mqtt-text",
    "auth_pass": "made-up-auth-text",
}
_SECRET_KEYS = {"wifiPass", "mqttPass", "authPass", "scriptHostKey"}


def _build(fields: dict[str, Any]) -> SystemUpdate:
    return SystemUpdate(**fields)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class _Box:
    """The address of a container of its own and the kind of client to use."""

    def __init__(self, url: str, kind: str) -> None:
        self.url = url
        self.kind = kind

    def client(
        self, username: str | None = None, password: str | None = None
    ) -> _Clock:
        if self.kind == "sync":
            return AwtrixClient(self.url, username=username, password=password)
        return AsyncAwtrixClient(self.url, username=username, password=password)

    def put(self, body: dict[str, object]) -> int:
        """Send a body as it is, and return the status."""
        return httpx.put(self.url + _PATH, json=body, timeout=30).status_code

    def raw(self, *, secrets: bool = False) -> dict[str, object]:
        answer = httpx.get(
            self.url + _PATH + ("?secrets=1" if secrets else ""), timeout=30
        )
        assert answer.status_code == 200
        body = answer.json()
        assert isinstance(body, dict)
        return body

    def state(self) -> dict[str, object]:
        """Return all keys with the secrets, each of which is replaced by its digest."""
        return {
            key: _digest(value)
            if key in _SECRET_KEYS and isinstance(value, str)
            else value
            for key, value in self.raw(secrets=True).items()
        }


@pytest.fixture
def address() -> Iterator[str]:
    """Return the address of a container of its own, which is removed after."""
    with start_container(_NAME) as container:
        url = container.wait_until_answering()
        # Only a program of this computer is written to.
        check_target(url, allow_remote=False)
        yield url


@pytest.fixture(params=["sync", "async"])
def box(request: pytest.FixtureRequest, address: str) -> _Box:
    """Return a container of its own with the kind of client of the test."""
    return _Box(address, request.param)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AsyncAwtrixClient):
        await clock.aclose()
    else:
        clock.close()


async def test_a_change_of_one_field_is_read_back_and_the_others_stay(
    box: _Box,
) -> None:
    # WRITE: changes a container of its own.
    clock = box.client()
    try:
        before = box.raw()

        config = await resolve(clock.system.update(SystemUpdate(temp_decimals=2)))

        after = box.raw()
        assert config.temp_decimals == 2
        assert {k: v for k, v in after.items() if k != "tempDecimals"} == {
            k: v for k, v in before.items() if k != "tempDecimals"
        }
        assert after["tempDecimals"] == 2
        assert config.model_dump(by_alias=True, exclude_none=True) == after
    finally:
        await _close(clock)


async def test_the_secrets_are_stored_and_the_answer_has_none(box: _Box) -> None:
    # WRITE: changes a container of its own.
    clock = box.client()
    try:
        config = await resolve(clock.system.update(_build(_FAKE)))

        assert config.wifi_pass is None
        assert config.mqtt_pass is None
        assert config.auth_pass is None
        assert not set(config.model_extra or {}) & _SECRET_KEYS
        assert not set(box.raw()) & _SECRET_KEYS
        stored = await resolve(clock.system.get(include_secrets=True))
        for name, text in _FAKE.items():
            secret = getattr(stored, name)
            assert secret is not None
            assert _digest(secret.get_secret_value()) == _digest(text)
    finally:
        await _close(clock)


async def test_an_empty_secret_is_refused_before_a_request_and_changes_nothing(
    box: _Box,
) -> None:
    # WRITE: changes a container of its own.
    clock = box.client()
    try:
        await resolve(clock.system.update(_build(_FAKE)))
        before = box.state()

        for name in (*_FAKE, "script_host_key"):
            with pytest.raises(ValueError, match=f"{name} must not be empty"):
                _build({name: ""})
        constructed = SystemUpdate.model_construct(wifi_pass="")
        with pytest.raises(ValueError, match="wifi_pass must not be empty"):
            await resolve(clock.system.update(constructed))

        assert box.state() == before
    finally:
        await _close(clock)


def test_the_device_keeps_a_secret_that_it_gets_empty(address: str) -> None:
    # WRITE: changes a container of its own. This is the reason for the refusal.
    box = _Box(address, "sync")
    assert box.put({"wifiPass": _FAKE["wifi_pass"]}) == 200
    before = box.state()

    status = box.put({"wifiPass": ""})

    assert status == 200
    assert box.state() == before
    assert before["wifiPass"] == _digest(_FAKE["wifi_pass"])


async def test_a_value_that_the_device_refuses_changes_nothing(box: _Box) -> None:
    # WRITE: sends changes that a container of its own refuses.
    clock = box.client()
    try:
        before = box.state()

        with pytest.raises(InvalidValueError) as out_of_range:
            await resolve(clock.system.update(SystemUpdate(mqtt_port=0)))
        with pytest.raises(InvalidValueError) as no_host:
            await resolve(clock.system.update(SystemUpdate(mqtt_enabled=True)))
        with pytest.raises(InvalidValueError) as no_user:
            await resolve(clock.system.update(SystemUpdate(auth_enabled=True)))
        with pytest.raises(InvalidValueError) as empty_name:
            await resolve(clock.system.update(SystemUpdate(wifi_ssid="")))

        assert out_of_range.value.field == "mqttPort"
        assert no_host.value.field == "mqttHost"
        assert no_user.value.field == "authUser"
        assert empty_name.value.field == "wifiSsid"
        assert out_of_range.value.status == 422
        assert box.state() == before
    finally:
        await _close(clock)


def test_an_unknown_key_is_ignored_by_the_device_and_refused_by_the_model(
    address: str,
) -> None:
    # WRITE: sends a key that a container of its own ignores.
    box = _Box(address, "sync")
    before = box.state()

    status = box.put({"wifiPas": "x", "zzUnknown": 1})

    assert status == 200
    assert box.state() == before
    with pytest.raises(ValueError, match="Extra inputs are not permitted"):
        _build({"wifiPas": "x"})


async def test_the_key_of_the_script_host_is_kept_only_with_a_host(box: _Box) -> None:
    # WRITE: changes a container of its own.
    clock = box.client()
    key = "ab" * 32
    try:
        await resolve(clock.system.update(SystemUpdate(script_host_key=key)))
        alone = box.state()
        await resolve(
            clock.system.update(
                SystemUpdate(script_host="host.invalid:9", script_host_key=key)
            )
        )
        paired = box.state()
        with pytest.raises(InvalidValueError) as caught:
            await resolve(clock.system.update(SystemUpdate(script_host_key="zz" * 32)))
        unchanged = box.state()
        await resolve(clock.system.update(SystemUpdate(script_host="")))
        cleared = box.state()

        assert alone["scriptHostKey"] == _digest("")
        assert paired["scriptHost"] == "host.invalid:9"
        assert paired["scriptHostKey"] == _digest(key)
        assert cleared["scriptHostKey"] == _digest("")
        assert caught.value.field == "scriptHostKey"
        assert unchanged == paired
    finally:
        await _close(clock)


async def test_a_login_can_be_switched_on_and_off_with_a_new_client(box: _Box) -> None:
    # WRITE: switches the login of a container of its own on and off.
    first = box.client()
    user, password = "made-up-user", _FAKE["auth_pass"]
    try:
        await resolve(
            first.system.update(
                SystemUpdate(auth_enabled=True, auth_user=user, auth_pass=password)
            )
        )
        with pytest.raises(AuthenticationError):
            await resolve(first.system.get())
    finally:
        await _close(first)

    second = box.client(username=user, password=password)
    try:
        assert (await resolve(second.system.get())).auth_enabled is True
        await resolve(second.system.update(SystemUpdate(auth_pass="made-up-other")))
        with pytest.raises(AuthenticationError):
            await resolve(second.system.get())
    finally:
        await _close(second)

    third = box.client(username=user, password="made-up-other")
    try:
        config = await resolve(third.system.update(SystemUpdate(auth_enabled=False)))
        assert config.auth_enabled is False
    finally:
        await _close(third)
    anonymous = box.client()
    try:
        assert (await resolve(anonymous.system.get())).auth_enabled is False
    finally:
        await _close(anonymous)
