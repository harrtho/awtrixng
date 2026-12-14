"""The ``system`` methods of the clients."""

from typing import TYPE_CHECKING, Final

from awtrixng._polling import Polling, check_arguments
from awtrixng._requests.system import get_system, get_wifi_scan, update_system
from awtrixng.exceptions import RequestTimeout, UnavailableError
from awtrixng.models.system import SystemConfig, SystemUpdate, WifiNetwork

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


# What an attempt of the scan may fail with while the clock is busy. Everything
# else, such as a wrong password or a lost connection, ends the scan with that
# error.
_TOLERATED: Final = (RequestTimeout, UnavailableError)


def _new_polling(timeout: float, interval: float, now: float) -> Polling:
    return Polling(
        timeout=timeout,
        interval=interval,
        now=now,
        what="the Wi-Fi scan",
        pending="scanning",
    )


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

    def wifi_scan(
        self, *, timeout: float = 30.0, interval: float = 1.0
    ) -> list[WifiNetwork]:
        """Scan for Wi-Fi networks, and return the networks that the clock found.

        The first request starts a scan, and the clock answers that it is
        scanning until it has the list. The request is repeated every
        ``interval`` seconds until the list comes, which is returned at once,
        also when it is empty. The networks are in the order of the clock, with
        their duplicates. The clock delivers a list once, so the next call
        starts a new scan. A list that another client has started and not read
        can come back at the first request. Two calls at the same time share
        one result.
        ``timeout`` and ``interval`` are in seconds, can only be given by
        keyword, and must be numbers more than 0, or ``TypeError`` or
        ``ValueError`` is raised before anything is sent, with a message that
        shows no value.

        A request that times out, and an answer that the clock is busy or not
        available (503), are put up with and the scan goes on. Every other
        error ends the scan with that error at once: a wrong login
        (``AuthenticationError``), ``ForbiddenError``, an answer that is not
        valid (``InvalidResponseError``), a failed connection and the rest of
        the errors of the clock. A clock that is still scanning when ``timeout``
        is over raises ``RequestTimeout``, with the last error that was put up
        with as its cause, and a message that says that the clock kept
        answering that it was scanning. No request is sent after the time is
        up. ``timeout`` is a target, not a hard limit: each network phase of a
        request (connect, write, read, pool) waits for at most 5 seconds, less
        if ``timeout`` of the client or the time left is shorter, but httpx
        applies these limits to each phase, so one request can take longer.
        The sync client also does not count the time spent waiting for its
        lock. A busy clock is not asked again within one request, and the
        capabilities are neither asked for nor changed.

        The names of the networks can tell where the clock is, so ``repr`` of
        ``WifiNetwork`` leaves ``ssid`` and the unknown keys out, and its errors
        show no value. The logs of the library do not hold a name either. An
        entry without ``rssi`` or ``enc`` is kept with ``None``. An entry of the
        wrong type fails the whole answer with ``InvalidResponseError``, and no
        request follows, as the clock delivers a list once and a new request
        would start a new scan.

        awtrix-linux has no Wi-Fi interface and answered every request with an
        empty list at once, never with a scan that is going on, so ``202`` and
        the entries of the list were not seen on it. They follow the upstream
        description. What a scan does to the Wi-Fi link of a real clock is
        unknown. Nothing here was seen on a hardware clock.
        """
        check_arguments(timeout=timeout, interval=interval)
        client = self._client
        polling = _new_polling(timeout, interval, client._monotonic())
        while True:
            attempt_timeout = polling.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise polling.expired()
            try:
                networks = client._attempt(get_wifi_scan(attempt_timeout))
            except _TOLERATED as error:
                polling.failed(error)
            else:
                if networks is not None:
                    return networks
                polling.still_working()
            pause = polling.pause(client._monotonic())
            if pause is None:
                raise polling.expired()
            client._sleep(pause)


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

    async def wifi_scan(
        self, *, timeout: float = 30.0, interval: float = 1.0
    ) -> list[WifiNetwork]:
        """Scan for Wi-Fi networks, and return the networks that the clock found.

        Works like ``SystemResource.wifi_scan``, which describes the arguments,
        the errors and the limits of ``timeout``. A cancelled task stops the
        scan at once, and no error is swallowed. A request that is on its way
        can still reach the clock and take the list that it holds, which the
        clock delivers once. That does no harm: the next call starts a new scan.
        Nothing is cleaned up by a request after a cancellation.
        """
        check_arguments(timeout=timeout, interval=interval)
        client = self._client
        polling = _new_polling(timeout, interval, client._monotonic())
        while True:
            attempt_timeout = polling.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise polling.expired()
            try:
                networks = await client._attempt(get_wifi_scan(attempt_timeout))
            except _TOLERATED as error:
                polling.failed(error)
            else:
                if networks is not None:
                    return networks
                polling.still_working()
            pause = polling.pause(client._monotonic())
            if pause is None:
                raise polling.expired()
            await client._sleep(pause)
