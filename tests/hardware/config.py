"""What the hardware tests know about the clocks that they may use.

The addresses and the logins come from environment variables, which are never
written down in this repository. Nothing here prints them.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from pydantic import SecretStr


class ConfigError(Exception):
    """The variables of a clock are not usable. The message names no value."""


@dataclass(frozen=True)
class DeviceSpec:
    """A model of clock that the tests know, and what to expect of it."""

    id: str
    # The variables are this prefix and _URL, _USERNAME and _PASSWORD.
    prefix: str
    # The id of the platform in the capabilities.
    platform: str
    width: int
    height: int

    @property
    def url_variable(self) -> str:
        return f"{self.prefix}_URL"


@dataclass(frozen=True)
class DeviceConfig:
    """The address and the login of one clock.

    The fields that can hold a secret are left out of ``repr``.
    """

    spec: DeviceSpec
    url: str = field(repr=False)
    username: str | None = field(repr=False)
    password: SecretStr | None


TC001: Final = DeviceSpec("tc001", "AWTRIX_TC001", "esp32", 32, 8)
TC002: Final = DeviceSpec("tc002", "AWTRIX_TC002", "tc002", 52, 16)
SPECS: Final = (TC001, TC002)
URL_VARIABLES: Final = tuple(spec.url_variable for spec in SPECS)


def _value(environ: Mapping[str, str], variable: str) -> str | None:
    """Return a variable, or ``None`` if it is not set or blank."""
    value = environ.get(variable, "")
    return value if value.strip() else None


def read_device(
    spec: DeviceSpec, environ: Mapping[str, str] | None = None
) -> DeviceConfig | None:
    """Return the configuration of a clock, or ``None`` if it has no address.

    ``environ`` is the environment, unless another mapping is given. A user name
    without a password, or the reverse, raises ``ConfigError``, as the clients
    refuse it too.
    """
    environ = os.environ if environ is None else environ
    url = _value(environ, spec.url_variable)
    username_variable = f"{spec.prefix}_USERNAME"
    password_variable = f"{spec.prefix}_PASSWORD"
    username = _value(environ, username_variable)
    password = _value(environ, password_variable)
    if url is None:
        return None
    if (username is None) != (password is None):
        raise ConfigError(
            f"set both {username_variable} and {password_variable}, or neither"
        )
    return DeviceConfig(
        spec=spec,
        url=url,
        username=username,
        password=None if password is None else SecretStr(password),
    )
