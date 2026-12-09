"""The ``settings`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.settings import get_settings
from awtrixng.models.settings import Settings

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class SettingsResource:
    """The settings of the clock. Use it as ``client.settings``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self) -> Settings:
        """Read all settings of the clock.

        A clock answers only with the keys that it has, so a field of
        ``Settings`` is ``None`` if its key was not sent. ``model_fields_set``
        tells that apart from a ``null`` that was sent. Test a switch with
        ``is True`` or ``is False``, as ``None`` is neither. awtrix-linux sent
        all 46 keys that the model knows, with ``null`` for each color that was
        not set, and it answered the same for every request, whatever query or
        body came with it. It answered ``GET`` and ``PATCH`` on the route and
        refused ``HEAD`` with 405.

        Only this one request is sent, and the capabilities are not asked for.
        ``ForbiddenError`` is raised while the clock is in setup mode, which
        the upstream description gives for the routes of the settings and which
        was not seen on a clock. An answer that is not a JSON object, or that
        holds a value that cannot be read as the type of its field, raises
        ``InvalidResponseError``. The parsing is lax and converts some values: a
        switch sent as ``"yes"`` or ``1`` reads ``True``.
        Unknown keys stay in ``model_extra``.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(get_settings())


class AsyncSettingsResource:
    """The settings of the clock. Use it as ``client.settings``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self) -> Settings:
        """Read all settings of the clock.

        A clock answers only with the keys that it has, so a field of
        ``Settings`` is ``None`` if its key was not sent. ``model_fields_set``
        tells that apart from a ``null`` that was sent. Test a switch with
        ``is True`` or ``is False``, as ``None`` is neither. awtrix-linux sent
        all 46 keys that the model knows, with ``null`` for each color that was
        not set, and it answered the same for every request, whatever query or
        body came with it. It answered ``GET`` and ``PATCH`` on the route and
        refused ``HEAD`` with 405.

        Only this one request is sent, and the capabilities are not asked for.
        ``ForbiddenError`` is raised while the clock is in setup mode, which
        the upstream description gives for the routes of the settings and which
        was not seen on a clock. An answer that is not a JSON object, or that
        holds a value that cannot be read as the type of its field, raises
        ``InvalidResponseError``. The parsing is lax and converts some values: a
        switch sent as ``"yes"`` or ``1`` reads ``True``.
        Unknown keys stay in ``model_extra``.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(get_settings())
