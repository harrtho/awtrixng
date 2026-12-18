"""The asynchronous client."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Final, Self, TypeVar

import httpx
from pydantic import SecretStr

from awtrixng._requests.base import Operation, Requirement, read_answer
from awtrixng._requests.capabilities import CapabilityCache, get_capabilities
from awtrixng._requests.device import get_plain_version
from awtrixng._requests.limits import (
    SizeCheck,
    check_size,
    payload_too_large,
    takes_body,
)
from awtrixng._requests.requirements import is_met, unsupported
from awtrixng._resources.activation import AsyncActivationResource
from awtrixng._resources.apps import AsyncAppsResource
from awtrixng._resources.audio import AsyncAudioResource
from awtrixng._resources.device import AsyncDeviceResource
from awtrixng._resources.display import AsyncDisplayResource
from awtrixng._resources.files import AsyncFilesResource
from awtrixng._resources.gamepad import AsyncGamepadResource
from awtrixng._resources.icons import AsyncIconsResource
from awtrixng._resources.indicators import AsyncIndicatorsResource
from awtrixng._resources.maintenance import AsyncMaintenanceResource
from awtrixng._resources.mqtt_tls import AsyncMqttTlsResource
from awtrixng._resources.notifications import AsyncNotificationsResource
from awtrixng._resources.oauth import AsyncOAuthResource
from awtrixng._resources.script_host import AsyncScriptHostResource
from awtrixng._resources.scripts import AsyncScriptsResource
from awtrixng._resources.secrets import AsyncSecretsResource
from awtrixng._resources.settings import AsyncSettingsResource
from awtrixng._resources.speech import AsyncSpeechResource
from awtrixng._resources.system import AsyncSystemResource
from awtrixng._resources.voice import AsyncVoiceResource
from awtrixng._transport import (
    RequestArguments,
    check_web_ui,
    client_config,
    drop_location,
    log_answer,
    no_cookies,
    request_arguments,
    request_failure,
    retry_delay,
)
from awtrixng._waiting import EmptyVersionError
from awtrixng.exceptions import (
    ApiError,
    AwtrixError,
    ConnectionFailed,
    InvalidResponseError,
    NotFoundError,
)
from awtrixng.models.capabilities import Capabilities

_T = TypeVar("_T")

# Seconds that a request waits before it starts, so that a cancellation which is
# already due stops it. See AsyncAwtrixClient._start.
_DELIVERY_DELAY: Final = 0.001
# A cancelled caller leaves the task of its request behind. The event loop only
# keeps weak references to tasks, so each one is kept here until it ends.
_RUNNING_REQUESTS: Final[set["asyncio.Task[httpx.Response]"]] = set()


async def _drop_location(response: httpx.Response) -> None:
    drop_location(response)


class AsyncAwtrixClient:
    """A client of one clock for use with ``asyncio``.

    It takes the same arguments as ``AwtrixClient`` and behaves like it.
    ``allow_web_ui_routes`` permits the operations that act like the web UI of
    the clock. It is off by default. For such an operation the client then sends
    a marker header with the value ``1`` and an ``Origin`` header made of
    ``http://`` and the address of the clock, built from the host and the port.
    Without it the operation raises ``WebUiRoutesDisabledError`` before anything
    is sent, also before the capabilities are read. It should stay off for code
    that handles input that is not trusted. ``transport`` replaces the network
    transport of httpx, for example in tests.

    Redirects are not followed, cookies are ignored and proxy settings of the
    environment are not used. Only one request at a time is sent, also if several
    tasks use the client; waiting for the others has no time limit. Close the
    client after use, or use it in an ``async with`` statement.

    A task can be cancelled at any time without harm to the client, and stops at
    once. A request that is already under way is not cancelled with it: it still
    reaches the clock, which may carry it out, and the next request waits until
    it has ended. Closing the client or the event loop aborts it. As the timeouts
    limit each network phase and not a whole request, such a request can keep the
    next one waiting for longer than ``timeout``.
    """

    def __init__(
        self,
        host: str,
        *,
        port: int | None = None,
        username: str | None = None,
        password: str | SecretStr | None = None,
        timeout: float = 10.0,
        upload_timeout: float = 120.0,
        max_retries: int = 3,
        allow_web_ui_routes: bool = False,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = client_config(
            host,
            port=port,
            username=username,
            password=password,
            timeout=timeout,
            upload_timeout=upload_timeout,
            max_retries=max_retries,
            allow_web_ui_routes=allow_web_ui_routes,
        )
        self._http = httpx.AsyncClient(
            cookies=no_cookies(),
            event_hooks={"response": [_drop_location]},
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )
        # Held while a request is under way, also if its caller was cancelled.
        self._lock = asyncio.Lock()
        self._running: asyncio.Task[httpx.Response] | None = None
        self._closed = False
        self._sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
        self._monotonic: Callable[[], float] = time.monotonic
        self._capability_cache = CapabilityCache()
        self.activation = AsyncActivationResource(self)
        self.apps = AsyncAppsResource(self)
        self.audio = AsyncAudioResource(self)
        self.device = AsyncDeviceResource(self)
        self.display = AsyncDisplayResource(self)
        self.files = AsyncFilesResource(self)
        self.gamepad = AsyncGamepadResource(self)
        self.icons = AsyncIconsResource(self)
        self.indicators = AsyncIndicatorsResource(self)
        self.maintenance = AsyncMaintenanceResource(self)
        self.mqtt_tls = AsyncMqttTlsResource(self)
        self.notifications = AsyncNotificationsResource(self)
        self.oauth = AsyncOAuthResource(self)
        self.script_host = AsyncScriptHostResource(self)
        self.scripts = AsyncScriptsResource(self)
        self.secrets = AsyncSecretsResource(self)
        self.settings = AsyncSettingsResource(self)
        self.speech = AsyncSpeechResource(self)
        self.system = AsyncSystemResource(self)
        self.voice = AsyncVoiceResource(self)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the connections. The client cannot send requests afterwards.

        A request that is under way is aborted.
        """
        self._closed = True
        running = self._running
        try:
            if running is not None:
                # What cancelling leaves behind in the pool of httpx is
                # discarded together with the pool.
                running.cancel()
                await asyncio.wait((running,))
        finally:
            await self._http.aclose()

    async def _send(self, operation: Operation[_T]) -> _T:
        # First of all, so that a refused operation reads no capabilities.
        check_web_ui(self._config, operation)
        # No lock is held here, as the check can send a request of its own.
        if operation.requirements:
            await self._require(operation.requirements)
        arguments = request_arguments(self._config, operation)
        await self._check_body_size(operation, arguments)
        retries = 0
        while True:
            response = await self._exchange(operation, arguments)
            answer = response.status_code, response.headers, response.content
            delay = retry_delay(self._config, retries, *answer)
            if delay is None:
                break
            # Without the lock, so that other requests are not held up.
            await self._sleep(delay)
            retries += 1
        try:
            return read_answer(operation, *answer)
        except NotFoundError:
            await self._check_flags_after_not_found(operation.requirements)
            raise

    async def _attempt(self, operation: Operation[_T]) -> _T:
        """Send a request once, without any retry, and read the answer.

        A busy clock is not asked again here, the capabilities are not checked
        and a missing route is not looked into, as the caller decides what to do
        with every failure.
        """
        arguments = request_arguments(self._config, operation)
        response = await self._exchange(operation, arguments)
        return read_answer(
            operation, response.status_code, response.headers, response.content
        )

    async def _read_plain_version(self, timeout: float) -> str:
        """Read the version once, with ``timeout``, and without any retry."""
        version = await self._attempt(get_plain_version(timeout))
        if not version:
            raise EmptyVersionError("GET /version: the answer holds no version")
        return version

    async def _check_body_size(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> None:
        """Raise ``PayloadTooLargeError`` if the clock cannot take the body.

        Nothing is sent then. Only a body above 8192 bytes needs the
        platform of the clock, which is read once and cached. If it cannot be
        read because the clock answers with an error, a body of up to 2 MiB is
        sent, so that the clock decides, and a larger one is not. A request that
        fails to connect fails here as it would later. A request without a body
        is never checked, so the request for the capabilities does not need a
        check of its own.
        """
        content = arguments["content"]
        if content is None:
            return
        size = len(content)
        policy = operation.body_limit
        check = check_size(policy, size)
        if check is SizeCheck.REFUSE:
            raise payload_too_large(policy, size)
        if check is SizeCheck.SEND:
            return
        capabilities = self._capability_cache.value
        if capabilities is None:
            try:
                capabilities = await self._capabilities()
            except (ApiError, InvalidResponseError):
                if takes_body(None, size):
                    return
                raise payload_too_large(policy, size) from None
        platform = capabilities.platform.id
        if not takes_body(platform, size):
            raise payload_too_large(policy, size, platform)

    async def _capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The cached answer is returned if there is one and ``refresh`` is false.
        """
        cached = self._capability_cache.value
        if cached is not None and not refresh:
            return cached
        keep = self._capability_cache.keeper()
        capabilities = await self._send(get_capabilities())
        keep(capabilities)
        return capabilities

    async def _require(self, requirements: tuple[Requirement, ...]) -> None:
        """Raise ``UnsupportedFeatureError`` unless the clock meets all requirements.

        The error names the first requirement, in order, that is not met.
        """
        capabilities = self._capability_cache.value
        if capabilities is None or not all(
            is_met(requirement, capabilities) for requirement in requirements
        ):
            # Nothing is cached, or what is cached may be out of date.
            capabilities = await self._capabilities(refresh=True)
            for requirement in requirements:
                if not is_met(requirement, capabilities):
                    raise unsupported(requirement, capabilities)

    async def _check_flags_after_not_found(
        self, requirements: tuple[Requirement, ...]
    ) -> None:
        """Raise ``UnsupportedFeatureError`` if a 404 means that a feature is gone.

        A route behind a flag answers 404 once the clock has dropped the flag, but
        such a route can also miss what was asked for. So the capabilities are
        read again to tell these apart, once for all requirements with flags.
        If that fails, also because the client has been closed, nothing is
        raised. The error names the first of them, in order, that is not met.
        """
        flagged = [requirement for requirement in requirements if requirement.flags]
        if not flagged:
            return
        try:
            capabilities = await self._capabilities(refresh=True)
        except AwtrixError:
            return
        except RuntimeError:
            # Raised for a closed client. Anything else is a fault to be seen.
            if not self._closed:
                raise
            return
        for requirement in flagged:
            if not is_met(requirement, capabilities):
                raise unsupported(requirement, capabilities)

    async def _exchange(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> httpx.Response:
        """Send a request once and return the answer.

        A cancellation must not reach httpx, whose connection pool can lose a
        connection with each one until none is left. So the request runs in a
        task of its own, which goes on if the caller is cancelled.
        """
        request = await self._start(operation, arguments)
        # Unlike awaiting the task, this does not cancel it with the caller.
        await asyncio.wait((request,))
        if request.cancelled():
            # By aclose, or by someone who cancels all tasks of the loop.
            raise ConnectionFailed(
                f"{operation.method} {operation.path} was aborted "
                "before it was answered"
            )
        response = request.result()
        log_answer(operation, response.status_code)
        return response

    async def _start(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> "asyncio.Task[httpx.Response]":
        """Wait for the turn of a request and return the task that sends it.

        The lock is held until that task ends. A caller that is cancelled here
        has sent nothing.
        """
        await self._lock.acquire()
        try:
            # Taking a free lock does not yield, so a cancellation that is
            # pending, or whose deadline has passed, has not arrived yet. While
            # waiting for a timer, every deadline that has passed fires, and what
            # it sets off runs, before this task goes on.
            await asyncio.sleep(_DELIVERY_DELAY)
            if self._closed:
                raise RuntimeError("cannot send a request, the client has been closed")
            request = asyncio.create_task(self._request(operation, arguments))
        except BaseException:
            self._lock.release()
            raise
        self._running = request
        _RUNNING_REQUESTS.add(request)
        # Releases the lock, also if the task is cancelled before it starts.
        request.add_done_callback(self._end_request)
        return request

    async def _request(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> httpx.Response:
        try:
            return await self._http.request(**arguments)
        except httpx.RequestError as error:
            failure = request_failure(operation, error)
        finally:
            # Here rather than in the caller, which may have been cancelled.
            if operation.drops_capabilities:
                self._capability_cache.drop()
        # Raised outside of the handler, so that the error of httpx, which holds
        # the request, does not become the context.
        raise failure

    def _end_request(self, request: "asyncio.Task[httpx.Response]") -> None:
        _RUNNING_REQUESTS.discard(request)
        self._running = None
        if not request.cancelled():
            # Nobody may be left to see the error, which asyncio would report.
            request.exception()
        self._lock.release()
