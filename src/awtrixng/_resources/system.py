"""The ``system`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.system import get_system, update_system
from awtrixng.models.system import SystemConfig, SystemUpdate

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

    def update(self, update: SystemUpdate) -> SystemConfig:
        """Change the configuration of the system, and return the new one.

        Only the fields that ``update`` sets are sent, so the clock keeps the
        others. It changes nothing if it answers with an error. The answer is
        the configuration as ``get`` reads it, without the secrets. A secret is
        sent as text in the body of the request and nowhere else, and it is
        masked in ``repr`` and in dumps of ``update``. The clock ignores an empty
        ``wifi_pass``, ``mqtt_pass``, ``auth_pass`` and ``script_host_key``, so
        an empty one raises ``ValueError`` before anything is sent, and a
        secret cannot be cleared. ``ValueError`` is also raised for an
        ``update`` that is no ``SystemUpdate`` and for one that sets nothing.
        The messages show no value. The cached capabilities are dropped after
        the request, whether it succeeds or not.

        A change can make the clock unreachable, or ask for a new client: the
        network name and password, a static address with the gateway, the
        subnet and the DNS servers, the ``hostname``, the ``web_port`` and the
        login (``auth_enabled``, ``auth_user`` and ``auth_pass``). With a login
        switched on, a change of ``auth_user`` or ``auth_pass`` applies at once,
        and the client has to be made again with the new credentials. The
        library neither checks such a change nor restarts the clock, and most
        changes take effect only after a restart, which the upstream
        documentation lists for each key. An ``ip`` with a prefix such as
        ``/24`` is split into the address and the mask by the clock.
        ``net_static`` without an ``ip`` was stored with a success on
        awtrix-linux. A ``script_host_key`` that is sent while no
        ``script_host`` is stored was dropped with a success, and a
        ``script_host`` set to an empty text cleared the key.

        The clock answers ``422`` with the name of the field for a value that is
        out of range, for ``mqtt_enabled`` without a ``mqtt_host``, for
        ``auth_enabled`` without an ``auth_user`` and an ``auth_pass``, for an
        empty ``wifi_ssid`` and for a static address without a mask. That is
        ``InvalidValueError``, and the clock changes nothing. The upstream
        documentation says ``400`` for the rules of the pins, which is
        ``BadRequestError``, and ``403`` is ``ForbiddenError``. These answers
        and the errors for ``401``, ``405`` and ``415`` come from the general
        mapping of the errors. Seen on awtrix-linux: the ``422`` answers named
        here, ``401`` with a login switched on, ``403`` for a request with an
        ``Origin`` header, which the library does not send, ``405`` and
        ``415``. The pin rules and the keys of the panel and the pins were not
        seen: awtrix-linux has none of these keys and ignored them with a
        success. By the upstream documentation, a clock in setup mode accepts
        only ``wifi_ssid``, ``wifi_pass`` and ``hostname`` and answers ``403``
        for anything else, which was not seen. An ``ApiError`` carries the
        message of the clock as it was sent, so it would repeat a value that
        the clock echoes. awtrix-linux did not echo a body or a secret in the
        answers that were saved, and other firmware was not seen. Nothing was
        seen on a hardware clock.
        """
        return self._client._send(update_system(update))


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

    async def update(self, update: SystemUpdate) -> SystemConfig:
        """Change the configuration of the system, and return the new one.

        Only the fields that ``update`` sets are sent, so the clock keeps the
        others. It changes nothing if it answers with an error. The answer is
        the configuration as ``get`` reads it, without the secrets. A secret is
        sent as text in the body of the request and nowhere else, and it is
        masked in ``repr`` and in dumps of ``update``. The clock ignores an empty
        ``wifi_pass``, ``mqtt_pass``, ``auth_pass`` and ``script_host_key``, so
        an empty one raises ``ValueError`` before anything is sent, and a
        secret cannot be cleared. ``ValueError`` is also raised for an
        ``update`` that is no ``SystemUpdate`` and for one that sets nothing.
        The messages show no value. The cached capabilities are dropped after
        the request, whether it succeeds or not.

        A change can make the clock unreachable, or ask for a new client: the
        network name and password, a static address with the gateway, the
        subnet and the DNS servers, the ``hostname``, the ``web_port`` and the
        login (``auth_enabled``, ``auth_user`` and ``auth_pass``). With a login
        switched on, a change of ``auth_user`` or ``auth_pass`` applies at once,
        and the client has to be made again with the new credentials. The
        library neither checks such a change nor restarts the clock, and most
        changes take effect only after a restart, which the upstream
        documentation lists for each key. An ``ip`` with a prefix such as
        ``/24`` is split into the address and the mask by the clock.
        ``net_static`` without an ``ip`` was stored with a success on
        awtrix-linux. A ``script_host_key`` that is sent while no
        ``script_host`` is stored was dropped with a success, and a
        ``script_host`` set to an empty text cleared the key.

        The clock answers ``422`` with the name of the field for a value that is
        out of range, for ``mqtt_enabled`` without a ``mqtt_host``, for
        ``auth_enabled`` without an ``auth_user`` and an ``auth_pass``, for an
        empty ``wifi_ssid`` and for a static address without a mask. That is
        ``InvalidValueError``, and the clock changes nothing. The upstream
        documentation says ``400`` for the rules of the pins, which is
        ``BadRequestError``, and ``403`` is ``ForbiddenError``. These answers
        and the errors for ``401``, ``405`` and ``415`` come from the general
        mapping of the errors. Seen on awtrix-linux: the ``422`` answers named
        here, ``401`` with a login switched on, ``403`` for a request with an
        ``Origin`` header, which the library does not send, ``405`` and
        ``415``. The pin rules and the keys of the panel and the pins were not
        seen: awtrix-linux has none of these keys and ignored them with a
        success. By the upstream documentation, a clock in setup mode accepts
        only ``wifi_ssid``, ``wifi_pass`` and ``hostname`` and answers ``403``
        for anything else, which was not seen. An ``ApiError`` carries the
        message of the clock as it was sent, so it would repeat a value that
        the clock echoes. awtrix-linux did not echo a body or a secret in the
        answers that were saved, and other firmware was not seen. Nothing was
        seen on a hardware clock.
        """
        return await self._client._send(update_system(update))
