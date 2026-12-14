"""Tests of the configuration of the system against awtrix-linux.

The tests read it with ``system.get()`` on both clients. Everything they show
about the clock is observed on awtrix-linux, not seen on a clock: which keys the
clock sends depends on the clock and its firmware, and awtrix-linux sends none of
the keys of the panel and of the pins. The tests only read. They expect a new
clock, whose secrets are empty, and they never show the text of a secret.

No test provokes the answer 403 of the setup mode, as the harness cannot put the
program in that mode, and none sends an ``Origin`` header or a login, which the
library does not send.
"""

import hashlib

import httpx
from pydantic import SecretStr

from awtrixng import AsyncAwtrixClient, AwtrixClient, SystemConfig
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

_PATH = "/api/v1/system"
_SECRETS = {"wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"}
# Keys of hardware clocks that awtrix-linux does not send.
_NOT_SENT = {
    "mirror",
    "rotate",
    "panel_width",
    "panels",
    "panel_start",
    "panel_wiring",
    "panel_color_order",
    "panel_serpentine",
    "panel_chain_reverse",
    "panel_chain_serpentine",
    "pin_matrix",
    "pin_btn_left",
    "pin_btn_select",
    "pin_btn_right",
    "pin_battery",
    "pin_ldr",
    "pin_buzzer",
    "pin_i2c_sda",
    "pin_i2c_scl",
    "pin_df_rx",
    "pin_df_tx",
    "pin_i2s_bclk",
    "pin_i2s_lrclk",
    "pin_i2s_dout",
    "pin_i2s_mclk",
    "pin_amp_enable",
}


async def _read(
    clock: AwtrixClient | AsyncAwtrixClient, *, include_secrets: bool = False
) -> SystemConfig:
    return await resolve(clock.system.get(include_secrets=include_secrets))


async def test_the_configuration_is_read_with_the_keys_that_the_model_knows(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    config = await _read(clock)

    assert isinstance(config, SystemConfig)
    assert unknown_fields(config) == []
    assert (
        config.model_fields_set == set(SystemConfig.model_fields) - _SECRETS - _NOT_SENT
    )
    assert config.web_port == 8080
    assert config.mqtt_port == 1883
    assert config.auth_enabled is False
    assert config.scripting_enabled is True
    assert isinstance(config.ldr_gamma, float)


async def test_the_secrets_are_not_sent_without_the_flag(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    config = await _read(clock)

    for name in _SECRETS:
        assert getattr(config, name) is None
        assert name not in config.model_fields_set


async def test_the_secrets_are_secrets_with_the_flag(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    plain = await _read(clock)
    config = await _read(clock, include_secrets=True)

    assert unknown_fields(config) == []
    assert config.model_fields_set - plain.model_fields_set == _SECRETS
    for name in _SECRETS:
        secret = getattr(config, name)
        assert isinstance(secret, SecretStr)
        # Only the type and the mask are looked at, never the text.
        assert "SecretStr" in repr(secret)
    dumped = config.model_dump(mode="json")
    for name in _SECRETS:
        assert dumped[name] in ("", "**********")


async def _raw(url: str, query: str = "") -> httpx.Response:
    async with httpx.AsyncClient() as http:
        return await http.get(url + _PATH + query)


async def test_both_clients_read_the_same_configuration(
    clock: AwtrixClient | AsyncAwtrixClient, linux_url: str
) -> None:
    config = await _read(clock)
    other = await _read(clock, include_secrets=True)
    raw = (await _raw(linux_url)).json()

    assert config == SystemConfig.model_validate(raw)
    assert set(raw) == {
        SystemConfig.model_fields[name].alias for name in config.model_fields_set
    }
    assert other.model_fields_set == config.model_fields_set | _SECRETS


async def test_reading_changes_nothing(
    clock: AwtrixClient | AsyncAwtrixClient, linux_url: str
) -> None:
    # Only hashes are compared, so that a failure shows no text of an answer.
    async def digests() -> tuple[str, str]:
        return (
            hashlib.sha256((await _raw(linux_url, "?secrets=1")).content).hexdigest(),
            hashlib.sha256((await _raw(linux_url)).content).hexdigest(),
        )

    before = await digests()

    await _read(clock)
    await _read(clock, include_secrets=True)

    assert await digests() == before
