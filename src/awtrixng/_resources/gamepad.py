"""The ``gamepad`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.gamepad import get_gamepad
from awtrixng.models.gamepad import GamepadState

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class GamepadResource:
    """The gamepads of the clock. Use it as ``client.gamepad``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> GamepadState:
        """Read the state of the gamepads of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadState``. ``devices`` lists the slots for
        Bluetooth controllers, and ``remotes`` the phones that play through the
        clock. The names and addresses of controllers identify devices of
        people, so an answer that cannot be read raises ``InvalidResponseError``
        with a message that shows no value.

        The clock must report the capability flag ``gamepad``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``gamepad`` and ``gamepadRemote``
        and no ``ble``: two devices that are ``"unpaired"``, with an empty name
        and address and a ``player`` of ``None``, and an empty list of remotes.
        A phone that connects is listed as a remote for about a second after its
        last datagram. The states ``"pairing"``, ``"waiting"``,
        ``"connecting"`` and ``"ready"``, and a controller with a name, an
        address and a player, are the upstream description and were not seen.
        Nothing was seen on a TC002 or with a real controller.
        """
        return self._client._send(get_gamepad())


class AsyncGamepadResource:
    """The gamepads of the clock. Use it as ``client.gamepad``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> GamepadState:
        """Read the state of the gamepads of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``GamepadState``. ``devices`` lists the slots for
        Bluetooth controllers, and ``remotes`` the phones that play through the
        clock. The names and addresses of controllers identify devices of
        people, so an answer that cannot be read raises ``InvalidResponseError``
        with a message that shows no value.

        The clock must report the capability flag ``gamepad``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``gamepad`` and ``gamepadRemote``
        and no ``ble``: two devices that are ``"unpaired"``, with an empty name
        and address and a ``player`` of ``None``, and an empty list of remotes.
        A phone that connects is listed as a remote for about a second after its
        last datagram. The states ``"pairing"``, ``"waiting"``,
        ``"connecting"`` and ``"ready"``, and a controller with a name, an
        address and a player, are the upstream description and were not seen.
        Nothing was seen on a TC002 or with a real controller.
        """
        return await self._client._send(get_gamepad())
