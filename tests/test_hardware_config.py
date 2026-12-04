"""Tests for reading the configuration of the hardware tests."""

import pytest

from tests.hardware.config import (
    SPECS,
    TC001,
    TC002,
    ConfigError,
    DeviceConfig,
    read_device,
)

_URL = "http://tc001.invalid"


def test_the_clocks_have_variables_of_their_own() -> None:
    assert [spec.url_variable for spec in SPECS] == [
        "AWTRIX_TC001_URL",
        "AWTRIX_TC002_URL",
    ]
    assert (TC001.platform, TC002.platform) == ("esp32", "tc002")


@pytest.mark.parametrize(
    "environ", [{}, {"AWTRIX_TC001_URL": ""}, {"AWTRIX_TC001_URL": "  "}]
)
def test_a_clock_without_an_address_is_not_configured(environ: dict[str, str]) -> None:
    assert read_device(TC001, environ) is None


def test_the_other_clock_does_not_configure_this_one() -> None:
    assert read_device(TC001, {"AWTRIX_TC002_URL": _URL}) is None


def test_an_address_alone_is_enough() -> None:
    config = read_device(TC001, {"AWTRIX_TC001_URL": _URL})

    assert config is not None
    assert (config.spec, config.url) == (TC001, _URL)
    assert (config.username, config.password) == (None, None)


def test_the_login_is_read() -> None:
    environ = {
        "AWTRIX_TC002_URL": _URL,
        "AWTRIX_TC002_USERNAME": "admin",
        "AWTRIX_TC002_PASSWORD": "hunter2",
    }

    config = read_device(TC002, environ)

    assert config is not None
    assert config.username == "admin"
    assert config.password is not None
    assert config.password.get_secret_value() == "hunter2"


@pytest.mark.parametrize(
    "login",
    [
        {"AWTRIX_TC001_USERNAME": "admin"},
        {"AWTRIX_TC001_PASSWORD": "hunter2"},
        {"AWTRIX_TC001_USERNAME": "admin", "AWTRIX_TC001_PASSWORD": " "},
    ],
)
def test_half_a_login_is_refused_without_naming_its_values(
    login: dict[str, str],
) -> None:
    with pytest.raises(ConfigError) as error:
        read_device(TC001, {"AWTRIX_TC001_URL": _URL, **login})

    message = str(error.value)
    assert "AWTRIX_TC001_USERNAME" in message
    assert "AWTRIX_TC001_PASSWORD" in message
    secrets = [value.strip() for value in (*login.values(), _URL)]
    assert not any(secret in message for secret in secrets if secret)


def test_a_login_without_an_address_is_ignored() -> None:
    assert read_device(TC001, {"AWTRIX_TC001_USERNAME": "admin"}) is None


def test_the_environment_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWTRIX_TC001_URL", _URL)
    monkeypatch.delenv("AWTRIX_TC002_URL", raising=False)

    assert read_device(TC001) is not None
    assert read_device(TC002) is None


def test_the_text_of_a_configuration_shows_no_secret() -> None:
    config = read_device(
        TC001,
        {
            "AWTRIX_TC001_URL": "http://user:hunter2@tc001.invalid",
            "AWTRIX_TC001_USERNAME": "admin",
            "AWTRIX_TC001_PASSWORD": "hunter2",
        },
    )

    assert isinstance(config, DeviceConfig)
    shown = f"{config!r} {config}"
    assert not any(secret in shown for secret in ("hunter2", "admin", "tc001.invalid"))
