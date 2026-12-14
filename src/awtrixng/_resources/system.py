"""The ``system`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.system import get_system
from awtrixng.models.system import SystemConfig

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class SystemResource:
    """The configuration of the system of the clock. Use it as ``client.system``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self, *, include_secrets: bool = False) -> SystemConfig:
        """Read the configuration of the system of the clock.

        This is Wi-Fi, network, MQTT, Home Assistant, time zone, login, sensors,
        mirroring and scripting. The passwords and the key of the script host are
        left out of the answer unless ``include_secrets`` is ``True``, and then
        they are ``SecretStr``: they show a mask in ``repr`` and in dumps, and
        ``get_secret_value()`` is the deliberate way to the text. Only the
        reading of them is deliberate: the answer of a change (``PUT``) never
        holds them. ``include_secrets`` can only be given by keyword, and must be
        a ``bool``, or ``ValueError`` is raised before anything is sent, with a
        message that names the argument and shows no value. With ``False``
        there is no query. With ``True`` the query is ``secrets=1``. The clock
        gives the secrets for any ``secrets`` parameter, ``secrets=0`` too, so
        that is never sent. awtrix-linux gave them for the parameter in
        lower case only, and did not for ``SECRETS=1``.

        Only this one request is sent, and the capabilities are not asked for.
        awtrix-linux sent 50 keys, 54 with the secrets, and none of the panel,
        the pins and the like, so a field is ``None`` when its key was not sent,
        and ``model_fields_set`` tells that apart from a ``null``. With a login
        switched on, a call without the right credentials raises
        ``AuthenticationError``, which was seen on awtrix-linux. By the upstream
        description a request for the secrets that comes from another web page
        is answered with 403, and awtrix-linux did this for a request with an
        ``Origin`` header, which the library does not send, so
        ``ForbiddenError`` is not expected in normal use. ``ForbiddenError`` is
        also meant for the setup mode, which was not seen on a clock. An answer
        that is not a JSON object, or that holds a value that cannot be read as
        the type of its field, raises ``InvalidResponseError`` with a message
        that shows no value.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(get_system(include_secrets=include_secrets))


class AsyncSystemResource:
    """The configuration of the system of the clock. Use it as ``client.system``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self, *, include_secrets: bool = False) -> SystemConfig:
        """Read the configuration of the system of the clock.

        This is Wi-Fi, network, MQTT, Home Assistant, time zone, login, sensors,
        mirroring and scripting. The passwords and the key of the script host are
        left out of the answer unless ``include_secrets`` is ``True``, and then
        they are ``SecretStr``: they show a mask in ``repr`` and in dumps, and
        ``get_secret_value()`` is the deliberate way to the text. Only the
        reading of them is deliberate: the answer of a change (``PUT``) never
        holds them. ``include_secrets`` can only be given by keyword, and must be
        a ``bool``, or ``ValueError`` is raised before anything is sent, with a
        message that names the argument and shows no value. With ``False``
        there is no query. With ``True`` the query is ``secrets=1``. The clock
        gives the secrets for any ``secrets`` parameter, ``secrets=0`` too, so
        that is never sent. awtrix-linux gave them for the parameter in
        lower case only, and did not for ``SECRETS=1``.

        Only this one request is sent, and the capabilities are not asked for.
        awtrix-linux sent 50 keys, 54 with the secrets, and none of the panel,
        the pins and the like, so a field is ``None`` when its key was not sent,
        and ``model_fields_set`` tells that apart from a ``null``. With a login
        switched on, a call without the right credentials raises
        ``AuthenticationError``, which was seen on awtrix-linux. By the upstream
        description a request for the secrets that comes from another web page
        is answered with 403, and awtrix-linux did this for a request with an
        ``Origin`` header, which the library does not send, so
        ``ForbiddenError`` is not expected in normal use. ``ForbiddenError`` is
        also meant for the setup mode, which was not seen on a clock. An answer
        that is not a JSON object, or that holds a value that cannot be read as
        the type of its field, raises ``InvalidResponseError`` with a message
        that shows no value.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(get_system(include_secrets=include_secrets))
