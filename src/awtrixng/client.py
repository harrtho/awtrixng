"""The synchronous client."""

import threading
import time
from collections.abc import Callable
from typing import Self, TypeVar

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
from awtrixng._resources.activation import ActivationResource
from awtrixng._resources.apps import AppsResource
from awtrixng._resources.audio import AudioResource
from awtrixng._resources.device import DeviceResource
from awtrixng._resources.display import DisplayResource
from awtrixng._resources.files import FilesResource
from awtrixng._resources.gamepad import GamepadResource
from awtrixng._resources.icons import IconsResource
from awtrixng._resources.indicators import IndicatorsResource
from awtrixng._resources.maintenance import MaintenanceResource
from awtrixng._resources.mqtt_tls import MqttTlsResource
from awtrixng._resources.notifications import NotificationsResource
from awtrixng._resources.oauth import OAuthResource
from awtrixng._resources.script_host import ScriptHostResource
from awtrixng._resources.scripts import ScriptsResource
from awtrixng._resources.secrets import SecretsResource
from awtrixng._resources.settings import SettingsResource
from awtrixng._resources.speech import SpeechResource
from awtrixng._resources.system import SystemResource
from awtrixng._resources.voice import VoiceResource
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
    InvalidResponseError,
    NotFoundError,
)
from awtrixng.models.capabilities import Capabilities

_T = TypeVar("_T")


class AwtrixClient:
    """A client of one clock.

    ``host`` is a name or an address, such as ``"awtrix.local"``,
    ``"192.168.1.20:8080"``, ``"http://awtrix.local"`` or ``"[fe80::1]"``. The
    port is 80 unless it is given in ``host`` or as ``port``. ``username`` and
    ``password`` are needed if the login of the clock is on. They are sent with
    HTTP Basic authentication, which does not encrypt them.

    ``timeout`` and ``upload_timeout``, for requests and for file uploads, are
    seconds. They limit each network phase of a request, such as connecting or
    waiting for the next part of the answer, not the request as a whole. A busy
    clock is asked again up to ``max_retries`` times; nothing else is retried.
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
    threads use the client; waiting for the others has no time limit. Close the
    client after use, or use it in a ``with`` statement.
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
        transport: httpx.BaseTransport | None = None,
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
        self._http = httpx.Client(
            cookies=no_cookies(),
            event_hooks={"response": [drop_location]},
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )
        self._lock = threading.Lock()
        self._sleep: Callable[[float], None] = time.sleep
        self._monotonic: Callable[[], float] = time.monotonic
        self._capability_cache = CapabilityCache()
        self.activation = ActivationResource(self)
        self.apps = AppsResource(self)
        self.audio = AudioResource(self)
        self.device = DeviceResource(self)
        self.display = DisplayResource(self)
        self.files = FilesResource(self)
        self.gamepad = GamepadResource(self)
        self.icons = IconsResource(self)
        self.indicators = IndicatorsResource(self)
        self.maintenance = MaintenanceResource(self)
        self.mqtt_tls = MqttTlsResource(self)
        self.notifications = NotificationsResource(self)
        self.oauth = OAuthResource(self)
        self.script_host = ScriptHostResource(self)
        self.scripts = ScriptsResource(self)
        self.secrets = SecretsResource(self)
        self.settings = SettingsResource(self)
        self.speech = SpeechResource(self)
        self.system = SystemResource(self)
        self.voice = VoiceResource(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the connections. The client cannot send requests afterwards."""
        self._http.close()

    def _send(self, operation: Operation[_T]) -> _T:
        # First of all, so that a refused operation reads no capabilities.
        check_web_ui(self._config, operation)
        # No lock is held here, as the check can send a request of its own.
        if operation.requirements:
            self._require(operation.requirements)
        arguments = request_arguments(self._config, operation)
        self._check_body_size(operation, arguments)
        retries = 0
        while True:
            response = self._exchange(operation, arguments)
            answer = response.status_code, response.headers, response.content
            delay = retry_delay(self._config, retries, *answer)
            if delay is None:
                break
            # Without the lock, so that other requests are not held up.
            self._sleep(delay)
            retries += 1
        try:
            return read_answer(operation, *answer)
        except NotFoundError:
            self._check_flags_after_not_found(operation.requirements)
            raise

    def _attempt(self, operation: Operation[_T]) -> _T:
        """Send a request once, without any retry, and read the answer.

        A busy clock is not asked again here, the capabilities are not checked
        and a missing route is not looked into, as the caller decides what to do
        with every failure.
        """
        arguments = request_arguments(self._config, operation)
        response = self._exchange(operation, arguments)
        return read_answer(
            operation, response.status_code, response.headers, response.content
        )

    def _read_plain_version(self, timeout: float) -> str:
        """Read the version once, with ``timeout``, and without any retry."""
        version = self._attempt(get_plain_version(timeout))
        if not version:
            raise EmptyVersionError("GET /version: the answer holds no version")
        return version

    def _check_body_size(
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
                capabilities = self._capabilities()
            except (ApiError, InvalidResponseError):
                if takes_body(None, size):
                    return
                raise payload_too_large(policy, size) from None
        platform = capabilities.platform.id
        if not takes_body(platform, size):
            raise payload_too_large(policy, size, platform)

    def _capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The cached answer is returned if there is one and ``refresh`` is false.
        """
        cached = self._capability_cache.value
        if cached is not None and not refresh:
            return cached
        keep = self._capability_cache.keeper()
        capabilities = self._send(get_capabilities())
        keep(capabilities)
        return capabilities

    def _require(self, requirements: tuple[Requirement, ...]) -> None:
        """Raise ``UnsupportedFeatureError`` unless the clock meets all requirements.

        The error names the first requirement, in order, that is not met.
        """
        capabilities = self._capability_cache.value
        if capabilities is None or not all(
            is_met(requirement, capabilities) for requirement in requirements
        ):
            # Nothing is cached, or what is cached may be out of date.
            capabilities = self._capabilities(refresh=True)
            for requirement in requirements:
                if not is_met(requirement, capabilities):
                    raise unsupported(requirement, capabilities)

    def _check_flags_after_not_found(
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
            capabilities = self._capabilities(refresh=True)
        except AwtrixError:
            return
        except RuntimeError:
            # Raised for a closed client. Anything else is a fault to be seen.
            if not self._http.is_closed:
                raise
            return
        for requirement in flagged:
            if not is_met(requirement, capabilities):
                raise unsupported(requirement, capabilities)

    def _exchange(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> httpx.Response:
        """Send a request once and return the answer."""
        with self._lock:
            response = self._request(operation, arguments)
        log_answer(operation, response.status_code)
        return response

    def _request(
        self, operation: Operation[object], arguments: RequestArguments
    ) -> httpx.Response:
        try:
            return self._http.request(**arguments)
        except httpx.RequestError as error:
            failure = request_failure(operation, error)
        finally:
            if operation.drops_capabilities:
                self._capability_cache.drop()
        # Raised outside of the handler, so that the error of httpx, which holds
        # the request, does not become the context.
        raise failure
