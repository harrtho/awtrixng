"""The ``system`` methods of the clients."""

from typing import TYPE_CHECKING, Final

from pydantic import SecretStr

from awtrixng._polling import Polling, check_arguments
from awtrixng._requests.device import reboot_device
from awtrixng._requests.system import (
    get_system,
    get_wifi_scan,
    update_system,
    wifi_setup_update,
)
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


def _check_reboot(reboot: object) -> None:
    if not isinstance(reboot, bool):
        raise ValueError(  # noqa: TRY004
            f"reboot must be a bool, not {type(reboot).__name__}"
        )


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

    def configure_wifi(
        self,
        ssid: str,
        password: str | SecretStr | None,
        *,
        hostname: str | None = None,
        reboot: bool = True,
    ) -> None:
        """Store the Wi-Fi network and the name of a clock, and restart it.

        By the upstream description, a clock that has no network, or none that
        it can join, starts a hotspot and a setup mode, which was not seen. This
        is the whole of the setup: the library sends only ``wifiSsid``,
        ``wifiPass`` and ``hostname``, and ``hostname`` only if it is given.
        ``ssid`` is a text of 1 to 32 bytes in UTF-8. ``password`` has no
        default and is a ``str``, a ``SecretStr`` or ``None``. ``None`` is an open network: ``wifiPass`` is
        not sent, and the clock keeps the password that it holds, as it ignores
        an empty one and a request cannot clear a secret. Only a factory reset or
        a restore clears it, so a clock that was set up before can still join the
        new network with the old password. An empty ``password`` raises
        ``ValueError``. The length of a WPA password is not checked here.
        ``hostname`` is ``None`` to keep the name, or one DNS label of 1 to 32
        letters, digits and hyphens, with no hyphen at either end and no
        ``.local``. These rules for ``ssid`` and ``hostname`` are a choice of this
        library. The clock itself did not apply them on awtrix-linux. The body of
        the request must have at most 1024 bytes, as the setup mode takes no
        more by the upstream description.

        ``reboot`` is ``True`` by default and must be a ``bool``. The values are
        stored by a ``PUT`` to ``/api/v1/system`` with only ``wifiSsid``,
        ``wifiPass`` and ``hostname``, and the clock is asked to restart once
        that has succeeded. Nothing is sent if one of the arguments is
        refused, which is ``ValueError`` with a message that names the argument
        and shows no value, and the restart is not asked for after an error of
        the ``PUT``. The restart that is asked for ends the connection: the
        method returns when the clock has answered, does not wait, and returns
        ``None``. After a restart the clock is on the network, and its address
        is another one, so a new client is needed. Look for the clock by its
        ``hostname`` with ``.local``, by a discovery or in the router, make
        a client for the address that is found, and call ``wait_until_online``
        of that client. ``wait_until_online`` of the client of the setup mode
        raises ``ForbiddenError``, as the upstream description says that the
        setup mode answers ``403`` to ``/api/v1/version``. The upstream
        description gives ``192.168.4.1`` for the address of the setup page.
        That was not seen.

        By the upstream description a clock of the ESP32 and S3 families only
        stores the values and waits for the restart, and a TC002 starts to
        connect on its own after the ``PUT``. ``reboot=False`` suits the TC002.
        The library does not look at the platform. Whoever uses ``reboot=False``
        has to restart the clock if it needs that.

        By the same description the setup mode takes no other field than the
        three, which was not seen. A login that is configured applies in the
        setup mode too. The hotspot of the setup is open, so anyone in range can
        change the settings. The clock tries the saved network again every 30 seconds on
        the ESP32 and S3 and every 60 seconds on the TC002. The cached
        capabilities are dropped after each of the two requests.

        An error of the ``PUT`` is raised as it is, for instance
        ``AuthenticationError``, ``ForbiddenError``, ``InvalidValueError`` for
        a name that the clock refuses, and ``DeviceBusyError``. An error of the
        restart is raised as it is as well, and then the values are stored:
        the call is safe to repeat. A ``503`` is retried for each of the two
        requests on its own. No exception of its own is raised. A secret is in
        the body of the request and nowhere else.

        Seen on awtrix-linux: the ``PUT`` with the three fields answered
        ``200``, and the values were stored. Without ``wifiPass`` the stored
        password stayed, also when the name changed, and an empty ``wifiPass``
        was ignored. The clock stored a ``hostname`` as it was sent, with
        capitals, dots, spaces, an umlaut, 100 characters and an empty text. It
        took a name of 33 bytes and more, a body of 2050 bytes and other keys in
        the same body. It has no setup mode and no Wi-Fi. After the restart the
        values were still there, and the program answered again after under a
        second on the same address. The setup mode, the answer ``403`` for
        other fields, the limit of the body, the stored password after a
        restart of a real clock and the behaviour of the TC002 and the ESP32
        were not seen. Nothing here was seen on a hardware clock.
        """
        _check_reboot(reboot)
        update = wifi_setup_update(ssid, password, hostname)
        client = self._client
        client._send(update_system(update))
        if reboot:
            client._send(reboot_device())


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

    async def configure_wifi(
        self,
        ssid: str,
        password: str | SecretStr | None,
        *,
        hostname: str | None = None,
        reboot: bool = True,
    ) -> None:
        """Store the Wi-Fi network and the name of a clock, and restart it.

        Works like ``SystemResource.configure_wifi``, which describes the
        arguments, the errors and what was seen. The two requests are sent one
        after the other. A task that is cancelled while the ``PUT`` is on its
        way can still have reached the clock, and one that is cancelled between
        the two requests leaves the values stored without the restart. No
        error is swallowed and the client can be used again. Nothing here was
        seen on a hardware clock.
        """
        _check_reboot(reboot)
        update = wifi_setup_update(ssid, password, hostname)
        client = self._client
        await client._send(update_system(update))
        if reboot:
            await client._send(reboot_device())
