"""The state of the gamepads of the clock."""

import re
from typing import Annotated, Any, Final

from pydantic import (
    Field,
    SecretStr,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from awtrixng.models.base import ResponseModel, _hide_unknown_secrets

_TOKEN: Final = re.compile(r"[0-9a-fA-F]{32}")


class GamepadDevice(ResponseModel):
    """One of the two slots for a Bluetooth controller, as the clock reports it.

    ``id`` is the number of the slot, ``state`` is ``"unpaired"``,
    ``"pairing"``, ``"waiting"``, ``"connecting"`` or ``"ready"`` by the
    upstream description, and ``name`` and ``address`` are the name and the
    Bluetooth address of the controller, both empty in a slot that holds none.
    ``player`` is the player that the controller plays, and ``None`` unless the
    controller is ready. ``state`` is a plain text, so that a new value of a
    newer firmware does not break the parsing.

    All five fields are required, and the types are strict: a missing one, or
    one of another type, fails the whole answer, and ``player`` has to be sent
    as a number or as ``null``. ``name`` and ``address`` identify a device of a
    person, so an error of the validation shows no value.

    Only unpaired slots, without a name and an address, were seen on
    ``awtrix-linux``, which had no Bluetooth. The other states are the upstream
    description.
    """

    id: StrictInt
    state: StrictStr
    name: StrictStr
    address: StrictStr
    player: StrictInt | None


class GamepadRemote(ResponseModel):
    """A phone that plays through the gamepad of the clock, as it is reported.

    ``session`` is the number of the session, ``name`` the name that the phone
    gave and ``player`` the player that it plays. All three are required, and
    the types are strict.

    On ``awtrix-linux`` a session ended about a second after the last datagram
    that it received, and a phone that gave no name was listed as ``"Phone"``.
    """

    session: StrictInt
    name: StrictStr
    player: StrictInt


class GamepadState(ResponseModel):
    """The state of the gamepads, as ``gamepad.state`` reads it.

    ``devices`` lists the slots for Bluetooth controllers, two by the upstream
    description and in every answer of ``awtrix-linux``; the length is not
    checked. ``remotes`` lists the phones that play through the clock, and is an
    empty list if the clock does not send the key. ``devices`` is required, and
    a missing one fails the whole answer. An error of the validation shows no
    value.
    """

    devices: list[GamepadDevice]
    remotes: list[GamepadRemote] = Field(default_factory=list)


class GamepadRemoteSession(ResponseModel):
    """A session of a phone that plays through the clock, as the clock opens it.

    ``port`` is the UDP port to which the controls are sent, ``token`` is the
    key of the session, ``player`` the player that the phone plays, 1 or 2, and
    ``session`` the number of the session. All four are required, and the types
    are strict: a missing one, or one of another type, fails the whole answer.

    ``token`` is a ``SecretStr`` of exactly 32 hexadecimal digits, capital
    letters included. It is the only authentication of the datagrams that the
    phone sends, so ``repr``, ``str``, ``model_dump`` and ``model_dump_json``
    show a mask, never the text, and ``get_secret_value()`` is the deliberate
    way to it. A key that is not known and holds ``pass``, ``key``, ``secret``,
    ``token``, ``pwd``, ``psk``, ``cred``, ``auth`` or ``bearer`` in its name is
    kept in ``model_extra`` and hidden the same way, as ``SystemConfig`` does
    it. Only those forms hide the token: the input of a failed validation is
    part of ``ValidationError.errors()`` and ``.json()``, and a pickle of the
    model holds the token. The library never exposes it that way, as an answer
    that cannot be read raises ``InvalidResponseError``, which shows no value
    of the answer.

    On ``awtrix-linux`` ``port`` was 4214 in every answer, which is the port in
    the container and not the one that a published port may have on the host.
    """

    port: Annotated[StrictInt, Field(ge=1, le=65535)]
    token: SecretStr
    player: Annotated[StrictInt, Field(ge=1, le=2)]
    session: Annotated[StrictInt, Field(ge=1, le=2**32 - 1)]

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)

    @field_validator("token", mode="before")
    @classmethod
    def _check_token(cls, value: object) -> object:
        text = value.get_secret_value() if isinstance(value, SecretStr) else value
        if type(text) is not str or _TOKEN.fullmatch(text) is None:
            raise ValueError("expected 32 hexadecimal digits")
        return text
