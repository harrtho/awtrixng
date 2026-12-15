"""The state of the gamepads of the clock."""

from pydantic import Field, StrictInt, StrictStr

from awtrixng.models.base import ResponseModel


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
