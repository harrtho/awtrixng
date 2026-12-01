"""The ``indicators`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.indicators import clear_indicator, set_indicator
from awtrixng.models.base import UNSET, Unset
from awtrixng.models.colors import ColorValue
from awtrixng.models.types import DurationValue

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class IndicatorsResource:
    """The three indicators of the clock. Use it as ``client.indicators``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def set(
        self,
        indicator: int,
        *,
        color: ColorValue | Unset | None = UNSET,
        blink_ms: DurationValue | Unset = UNSET,
        fade_ms: DurationValue | Unset = UNSET,
    ) -> None:
        """Change one indicator: 1, 2 or 3, counted from the top.

        What you leave out is not sent. At least one of ``color``, ``blink_ms``
        and ``fade_ms`` is required.

        ``color`` also decides whether the indicator is lit. ``None`` and black
        turn the light out, while the clock remembers the color it had. A color
        that is not black lights the indicator with it. A call that passes no
        color changes neither the color nor whether the indicator is lit.

        Blinking and fading are not carried over from earlier calls: if you omit
        ``blink_ms``, the blinking ends, and if you omit ``fade_ms``, the fading
        ends. Both take milliseconds or a ``timedelta`` from 0 to 65535 ms, and
        0 turns the effect off.

        ``ValueError`` is raised, and nothing is sent, for another indicator
        number, a call with none of the three, an invalid color and an invalid
        time.
        """
        self._client._send(
            set_indicator(indicator, color=color, blink_ms=blink_ms, fade_ms=fade_ms)
        )

    def clear(self, indicator: int) -> None:
        """Return an indicator to its blank state: dark, black and without effects.

        ``indicator`` is 1, 2 or 3. Any other value raises ``ValueError``.
        """
        self._client._send(clear_indicator(indicator))


class AsyncIndicatorsResource:
    """The three indicators of the clock. Use it as ``client.indicators``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def set(
        self,
        indicator: int,
        *,
        color: ColorValue | Unset | None = UNSET,
        blink_ms: DurationValue | Unset = UNSET,
        fade_ms: DurationValue | Unset = UNSET,
    ) -> None:
        """Change one indicator: 1, 2 or 3, counted from the top.

        What you leave out is not sent. At least one of ``color``, ``blink_ms``
        and ``fade_ms`` is required.

        ``color`` also decides whether the indicator is lit. ``None`` and black
        turn the light out, while the clock remembers the color it had. A color
        that is not black lights the indicator with it. A call that passes no
        color changes neither the color nor whether the indicator is lit.

        Blinking and fading are not carried over from earlier calls: if you omit
        ``blink_ms``, the blinking ends, and if you omit ``fade_ms``, the fading
        ends. Both take milliseconds or a ``timedelta`` from 0 to 65535 ms, and
        0 turns the effect off.

        ``ValueError`` is raised, and nothing is sent, for another indicator
        number, a call with none of the three, an invalid color and an invalid
        time.
        """
        await self._client._send(
            set_indicator(indicator, color=color, blink_ms=blink_ms, fade_ms=fade_ms)
        )

    async def clear(self, indicator: int) -> None:
        """Return an indicator to its blank state: dark, black and without effects.

        ``indicator`` is 1, 2 or 3. Any other value raises ``ValueError``.
        """
        await self._client._send(clear_indicator(indicator))
