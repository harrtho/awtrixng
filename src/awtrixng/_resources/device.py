"""The ``device`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.device import (
    get_state,
    get_version,
    reboot_device,
    sleep_device,
)
from awtrixng._waiting import TOLERATED, Waiting, check_arguments
from awtrixng.models.capabilities import Capabilities
from awtrixng.models.state import DeviceState
from awtrixng.models.types import DurationValue

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class DeviceResource:
    """The clock itself. Use it as ``client.device``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> DeviceState:
        """Return the state and the statistics of the clock."""
        return self._client._send(get_state())

    def version(self) -> str:
        """Return the version of the firmware."""
        return self._client._send(get_version())

    def capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The client reads this once and keeps it. With ``refresh=True`` it is read
        again.
        """
        # A copy, so that changes to it do not reach the cache of the client.
        return self._client._capabilities(refresh=refresh).model_copy(deep=True)

    def wait_until_online(
        self,
        *,
        timeout: float = 120.0,
        interval: float = 1.0,
        wait_for_offline: float = 0.0,
    ) -> str:
        """Wait until the clock answers, and return its version.

        The version is read from ``/version`` every ``interval`` seconds. A
        connection that fails, a request that times out, a busy or unavailable
        clock and an empty answer keep the wait going. Every other error, such as
        a wrong password, is raised at once. Any other answer with a body is
        returned as the version without a check, so a page of a proxy would count
        as the clock. A busy clock is not asked again within one attempt.

        ``timeout`` is a target, not a hard limit. Each network phase of an
        attempt (connect, write, read, pool) waits for at most 5 seconds, less if
        ``timeout`` of the client or the time left is shorter, but httpx applies
        these limits to each phase, so one attempt can take longer. The sync
        client also does not count the time spent waiting for its lock. If the
        clock has not answered by then, ``RequestTimeout`` is raised with the
        last error as its cause. That error can be an ``EmptyVersionError``, a
        subclass of ``InvalidResponseError``. The cached capabilities are dropped
        when the clock has answered, as it may offer something else after a
        restart.

        A clock that has just been asked to restart can still answer for a short
        time. With ``wait_for_offline``, the wait first lets it go away: for at
        most that many seconds, every answer is ignored until an attempt finds the
        clock gone, and then the first answer counts. A clock that answers all
        the time makes the call return after ``wait_for_offline`` seconds. An
        answer of a busy clock does not count as gone. ``wait_for_offline`` must
        be 0 or more and less than ``timeout``, which counts for both phases.

        The restart is only noticed if an attempt falls into the time in which
        the clock is gone. On ``awtrix-linux`` in a local container, a restart of
        the container took about 0.1 to 0.15 seconds, so a short ``interval``
        such as 0.05 to 0.1 is needed there. A restart of a real clock is
        expected to take seconds, for which the default ``interval`` is fine; this
        has not been seen on a clock.

        ``timeout``, ``interval`` and ``wait_for_offline`` are in seconds.
        ``TypeError`` or ``ValueError`` is raised for an argument that cannot be
        used, before anything is sent.
        """
        check_arguments(
            timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
        )
        client = self._client
        waiting = Waiting(
            timeout=timeout,
            interval=interval,
            wait_for_offline=wait_for_offline,
            now=client._monotonic(),
        )
        while True:
            attempt_timeout = waiting.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise waiting.expired()
            try:
                version = client._read_plain_version(attempt_timeout)
            except TOLERATED as error:
                waiting.failed(error)
            else:
                if waiting.answered(client._monotonic()):
                    client._capability_cache.drop()
                    return version
            pause = waiting.pause(client._monotonic())
            if pause is None:
                raise waiting.expired()
            client._sleep(pause)

    def reboot(self) -> None:
        """Restart the clock.

        The clock answers before it restarts, so the call returns ``None`` once
        it has answered, and nothing is waited for: a request that follows at
        once can fail with ``ConnectionFailed`` until the clock is back. Use
        ``wait_until_online`` for that, with ``wait_for_offline`` so that the
        wait does not take the last answers of the old program for a clock that
        is back. The request has no body, no query and no argument, and the
        library asks for no confirmation. The cached capabilities are dropped
        once the request has been sent, also if it failed, and are read again by
        the next call that needs them.

        The answer must say ``{"ok":true}``, otherwise ``InvalidResponseError``
        is raised. ``AuthenticationError`` is raised for a 401, and an answer of
        503 is retried and then raises ``DeviceBusyError``. If the connection is
        lost after the request was sent, the usual error is raised
        (``ConnectionFailed`` or ``RequestTimeout``), and the clock may have
        restarted all the same, as the library cannot tell.

        On ``awtrix-linux`` in a local container, the program answered 200 with
        ``{"ok":true}``, ended shortly after and was started again by Docker.
        The connection was dropped first, within about 0.01 to 0.11 seconds,
        then refused for a few tenths of a second, and the program answered again
        within 0.2 to 0.6 seconds in three restarts of one container, later ones
        taking longer.
        Nothing here was seen on a hardware clock, where a restart is expected to
        take seconds. By the upstream description, the route exists on every
        platform, also in the setup mode.
        """
        self._client._send(reboot_device())

    def sleep(self, duration: DurationValue) -> None:
        """Put the clock into deep sleep for ``duration``.

        ``duration`` is ``int`` milliseconds or a ``timedelta`` of whole
        milliseconds, from 1 ms to 2147483647 ms (2**31 - 1). The upper bound is
        a choice of this library, as the limit of the firmware is not known.
        ``ValueError`` is raised for a ``bool``, a ``float``, text, ``None``, a
        value outside the range and a ``timedelta`` that is not whole
        milliseconds, and nothing is sent, not even a request for the
        capabilities.

        Only an ESP32 and an ESP32-S3 sleep. The platform is read from the
        capabilities first, and ``UnsupportedFeatureError`` is raised without
        sending the sleep for a ``tc002`` and for ``linux``: by the upstream
        description a TC002 does not sleep but only restarts its program, and
        ``awtrix-linux`` answered 200 and restarted its program as well, so a
        sleep that was meant would be a silent restart. A platform id that the
        library does not know passes. If the capabilities cannot be read, the
        error is raised and nothing is sent.

        The clock answers before it sleeps, so the call returns ``None`` once it
        has answered. The answer must say ``{"ok":true}``, otherwise
        ``InvalidResponseError`` is raised. The clock cannot be reached over the
        network while it sleeps, and a sleep cannot be cancelled or ended from
        here. By the upstream description, a button can wake it earlier only if
        it is on a pin of the real-time clock; this was not seen. To wait for the
        clock afterwards, call ``wait_until_online`` with a ``timeout`` that is
        longer than the sleep plus the time to start. The cached capabilities are
        dropped once the request has been sent. If the connection is lost after
        the request was sent, the usual error is raised (``ConnectionFailed`` or
        ``RequestTimeout``), and the clock may have gone to sleep all the same.
        ``AuthenticationError`` is raised for a 401, and an answer of 503 is
        retried and then raises ``DeviceBusyError``. By the upstream description,
        the clock answers 422 for a duration that is not an integer above 0.
        ``awtrix-linux`` did so for 0, -1, text, a float, ``true``, ``null`` and
        a missing key, which the checks here make unlikely.

        Nothing here was seen on a hardware clock. On ``awtrix-linux`` the
        route answered 200 with ``{"ok":true}`` and restarted the program, also
        for 2**31, 2**32 + 1000, 2**63 and 2**64 ms.
        """
        self._client._send(sleep_device(duration))


class AsyncDeviceResource:
    """The clock itself. Use it as ``client.device``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> DeviceState:
        """Return the state and the statistics of the clock."""
        return await self._client._send(get_state())

    async def version(self) -> str:
        """Return the version of the firmware."""
        return await self._client._send(get_version())

    async def capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The client reads this once and keeps it. With ``refresh=True`` it is read
        again.
        """
        capabilities = await self._client._capabilities(refresh=refresh)
        # A copy, so that changes to it do not reach the cache of the client.
        return capabilities.model_copy(deep=True)

    async def wait_until_online(
        self,
        *,
        timeout: float = 120.0,
        interval: float = 1.0,
        wait_for_offline: float = 0.0,
    ) -> str:
        """Wait until the clock answers, and return its version.

        Works like ``DeviceResource.wait_until_online``, which describes the
        arguments, the errors and the limits of ``timeout``. A cancelled task
        stops the wait at once.
        """
        check_arguments(
            timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
        )
        client = self._client
        waiting = Waiting(
            timeout=timeout,
            interval=interval,
            wait_for_offline=wait_for_offline,
            now=client._monotonic(),
        )
        while True:
            attempt_timeout = waiting.attempt_timeout(
                client._config.timeout, client._monotonic()
            )
            if attempt_timeout is None:
                raise waiting.expired()
            try:
                version = await client._read_plain_version(attempt_timeout)
            except TOLERATED as error:
                waiting.failed(error)
            else:
                if waiting.answered(client._monotonic()):
                    client._capability_cache.drop()
                    return version
            pause = waiting.pause(client._monotonic())
            if pause is None:
                raise waiting.expired()
            await client._sleep(pause)

    async def reboot(self) -> None:
        """Restart the clock.

        The clock answers before it restarts, so the call returns ``None`` once
        it has answered, and nothing is waited for: a request that follows at
        once can fail with ``ConnectionFailed`` until the clock is back. Use
        ``wait_until_online`` for that, with ``wait_for_offline`` so that the
        wait does not take the last answers of the old program for a clock that
        is back. The request has no body, no query and no argument, and the
        library asks for no confirmation. The cached capabilities are dropped
        once the request has been sent, also if it failed, and are read again by
        the next call that needs them.

        The answer must say ``{"ok":true}``, otherwise ``InvalidResponseError``
        is raised. ``AuthenticationError`` is raised for a 401, and an answer of
        503 is retried and then raises ``DeviceBusyError``. If the connection is
        lost after the request was sent, the usual error is raised
        (``ConnectionFailed`` or ``RequestTimeout``), and the clock may have
        restarted all the same, as the library cannot tell.

        On ``awtrix-linux`` in a local container, the program answered 200 with
        ``{"ok":true}``, ended shortly after and was started again by Docker.
        The connection was dropped first, within about 0.01 to 0.11 seconds,
        then refused for a few tenths of a second, and the program answered again
        within 0.2 to 0.6 seconds in three restarts of one container, later ones
        taking longer.
        Nothing here was seen on a hardware clock, where a restart is expected to
        take seconds. By the upstream description, the route exists on every
        platform, also in the setup mode.

        A task that is cancelled while the request is under way can still have
        reached the clock, which then restarts.
        """
        await self._client._send(reboot_device())

    async def sleep(self, duration: DurationValue) -> None:
        """Put the clock into deep sleep for ``duration``.

        ``duration`` is ``int`` milliseconds or a ``timedelta`` of whole
        milliseconds, from 1 ms to 2147483647 ms (2**31 - 1). The upper bound is
        a choice of this library, as the limit of the firmware is not known.
        ``ValueError`` is raised for a ``bool``, a ``float``, text, ``None``, a
        value outside the range and a ``timedelta`` that is not whole
        milliseconds, and nothing is sent, not even a request for the
        capabilities.

        Only an ESP32 and an ESP32-S3 sleep. The platform is read from the
        capabilities first, and ``UnsupportedFeatureError`` is raised without
        sending the sleep for a ``tc002`` and for ``linux``: by the upstream
        description a TC002 does not sleep but only restarts its program, and
        ``awtrix-linux`` answered 200 and restarted its program as well, so a
        sleep that was meant would be a silent restart. A platform id that the
        library does not know passes. If the capabilities cannot be read, the
        error is raised and nothing is sent.

        The clock answers before it sleeps, so the call returns ``None`` once it
        has answered. The answer must say ``{"ok":true}``, otherwise
        ``InvalidResponseError`` is raised. The clock cannot be reached over the
        network while it sleeps, and a sleep cannot be cancelled or ended from
        here. By the upstream description, a button can wake it earlier only if
        it is on a pin of the real-time clock; this was not seen. To wait for the
        clock afterwards, call ``wait_until_online`` with a ``timeout`` that is
        longer than the sleep plus the time to start. The cached capabilities are
        dropped once the request has been sent. If the connection is lost after
        the request was sent, the usual error is raised (``ConnectionFailed`` or
        ``RequestTimeout``), and the clock may have gone to sleep all the same.
        ``AuthenticationError`` is raised for a 401, and an answer of 503 is
        retried and then raises ``DeviceBusyError``. By the upstream description,
        the clock answers 422 for a duration that is not an integer above 0.
        ``awtrix-linux`` did so for 0, -1, text, a float, ``true``, ``null`` and
        a missing key, which the checks here make unlikely.

        Nothing here was seen on a hardware clock. On ``awtrix-linux`` the
        route answered 200 with ``{"ok":true}`` and restarted the program, also
        for 2**31, 2**32 + 1000, 2**63 and 2**64 ms.

        A task that is cancelled while the request is under way can still have
        reached the clock, which then sleeps.
        """
        await self._client._send(sleep_device(duration))
