"""The rules that both clients follow when they send a request.

Nothing here does I/O.
"""

import logging
import re
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from ipaddress import IPv6Address
from threading import TIMEOUT_MAX
from typing import Final, TypedDict

import httpx
from pydantic import SecretStr

from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import BasicAuth, Operation, encode_json
from awtrixng._requests.errors import error_from_answer
from awtrixng.exceptions import (
    AwtrixError,
    ConnectionFailed,
    DeviceBusyError,
    InvalidResponseError,
    RequestTimeout,
    WebUiRoutesDisabledError,
)
from awtrixng.models.base import UNSET

_LOGGER: Final = logging.getLogger("awtrixng")

_DEFAULT_PORT: Final = 80
# Seconds to wait before a busy clock is asked again.
_DEFAULT_RETRY_DELAY: Final = 2.0
_MAXIMUM_RETRY_DELAY: Final = 30.0

_HOST: Final = re.compile(
    r"(?:(?i:http)://)?"
    r"(?:\[(?P<ipv6>[0-9A-Fa-f:.]+(?:%[A-Za-z0-9._-]+)?)\]"
    # A name can hold letters of any language.
    r"|(?P<name>(?:[A-Za-z0-9._-]|[^\x00-\x7f])+))"
    r"(?::(?P<port>[0-9]{1,5}))?/?"
)
# The host is not shown, as it can hold a password by mistake.
_INVALID_HOST: Final = (
    "host must be a name, name:port, http://name[:port] or an IPv6 address in brackets"
)
# What HTTP allows in the name and in the value of a header, without letters
# beyond ASCII, which httpx cannot encode.
_HEADER_NAME: Final = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_HEADER_VALUE: Final = re.compile(r"(?:[!-~](?:[ \t!-~]*[!-~])?)?")


@dataclass(frozen=True)
class ClientConfig:
    """What a client was created with, checked and ready for use."""

    base_url: str
    # What a browser on the page of the clock would send as Origin. It equals
    # the Host header of httpx for ``base_url``, which has no path and no https.
    origin: str
    # The password stays a SecretStr until a request is built.
    auth: BasicAuth | None = field(repr=False)
    timeout: float
    upload_timeout: float
    max_retries: int
    allow_web_ui_routes: bool


class RequestArguments(TypedDict):
    """The arguments of the ``request`` method of an httpx client."""

    method: str
    url: str
    params: Mapping[str, str] | None
    content: bytes | None
    headers: Mapping[str, str]
    auth: httpx.Auth | None
    timeout: float


def base_url(host: str, port: int | None = None) -> str:
    """Return the start of all URLs of a clock.

    ``host`` is a name or an address, optionally with ``http://`` in front, a port
    behind it and a final ``/``. An IPv6 address needs brackets. The port is 80
    unless it is given in ``host`` or as ``port``.
    """
    if port is not None and (isinstance(port, bool) or not isinstance(port, int)):
        raise TypeError("port must be an int")
    match = _HOST.fullmatch(host)
    if match is None:
        raise ValueError(_INVALID_HOST)
    if match["port"] is not None:
        if port is not None:
            raise ValueError("give the port in host or as port, not in both")
        port = int(match["port"])
    elif port is None:
        port = _DEFAULT_PORT
    if not 1 <= port <= 65535:
        raise ValueError("a port must be from 1 to 65535")
    address = match["name"] if match["ipv6"] is None else f"[{match['ipv6']}]"
    url = f"http://{address}:{port}"
    # The errors suppressed here show the host.
    with suppress(ValueError, httpx.InvalidURL):
        if match["ipv6"] is not None:
            IPv6Address(match["ipv6"])
        # httpx checks IPv4 addresses and names with letters beyond ASCII.
        parsed = httpx.URL(url)
        # The socket module encodes a host like this when it connects, and
        # refuses empty and long labels with an error that httpx lets through.
        parsed.raw_host.decode("ascii").encode("idna")
        # Reading the host decodes international names, which can fail too.
        if parsed.host:
            return url
    raise ValueError(_INVALID_HOST)


def _origin(url: str) -> str:
    # The netloc is what httpx sends as Host: lower case, punycode, brackets
    # around IPv6 and no port when it is 80.
    return "http://" + httpx.URL(url).netloc.decode("ascii")


def _http_auth(credentials: BasicAuth) -> httpx.BasicAuth:
    with suppress(UnicodeError):
        return httpx.BasicAuth(
            credentials.username, credentials.password.get_secret_value()
        )
    # The suppressed error holds the name or the password.
    raise ValueError("the user name or password cannot be encoded")


def _client_auth(
    username: str | None, password: str | SecretStr | None
) -> BasicAuth | None:
    if username is None and password is None:
        return None
    if username is None or password is None:
        raise ValueError("give both username and password, or neither")
    if not isinstance(username, str):
        raise TypeError("username must be a str")
    # A colon separates the name from the password.
    if ":" in username:
        raise ValueError("username must not contain a colon")
    if isinstance(password, str):
        password = SecretStr(password)
    if not (
        isinstance(password, SecretStr) and isinstance(password.get_secret_value(), str)
    ):
        raise TypeError("password must be a str or SecretStr")
    credentials = BasicAuth(username, password)
    # Fails here, not at the first request, when httpx cannot encode them.
    _http_auth(credentials)
    return credentials


def _check_timeout(name: str, seconds: float) -> None:
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        raise TypeError(f"{name} must be a number of seconds")
    # Longer times overflow in the socket module. NaN fails every comparison.
    if not 0 < seconds <= TIMEOUT_MAX:
        raise ValueError(
            f"{name} must be more than 0 and at most {TIMEOUT_MAX:.0f} seconds"
        )


def _check_max_retries(max_retries: int) -> None:
    if isinstance(max_retries, bool) or not isinstance(max_retries, int):
        raise TypeError("max_retries must be an int")
    if max_retries < 0:
        raise ValueError("max_retries must not be negative")


def client_config(
    host: str,
    *,
    port: int | None,
    username: str | None,
    password: str | SecretStr | None,
    timeout: float,
    upload_timeout: float,
    max_retries: int,
    allow_web_ui_routes: bool,
) -> ClientConfig:
    """Check the arguments of a client and return its configuration.

    An argument of the wrong type raises ``TypeError``, a wrong value
    ``ValueError``.
    """
    _check_timeout("timeout", timeout)
    _check_timeout("upload_timeout", upload_timeout)
    _check_max_retries(max_retries)
    if not isinstance(allow_web_ui_routes, bool):
        raise TypeError("allow_web_ui_routes must be a bool")
    url = base_url(host, port)
    return ClientConfig(
        base_url=url,
        origin=_origin(url),
        auth=_client_auth(username, password),
        timeout=timeout,
        upload_timeout=upload_timeout,
        max_retries=max_retries,
        allow_web_ui_routes=allow_web_ui_routes,
    )


def check_web_ui(config: ClientConfig, operation: Operation[object]) -> None:
    """Raise ``WebUiRoutesDisabledError`` if the client may not send the operation.

    Only an operation with a ``web_ui_header`` needs ``allow_web_ui_routes``.
    The message names neither the clock nor the operation.
    """
    if operation.web_ui_header is not None and config.allow_web_ui_routes is not True:
        raise WebUiRoutesDisabledError(
            "this operation acts like the web UI of the clock "
            "and needs allow_web_ui_routes=True"
        )


def _web_ui_headers(config: ClientConfig, marker: str) -> dict[str, str]:
    return {marker: "1", "Origin": config.origin}


def _check_web_ui_conflict(headers: Mapping[str, str], marker: str) -> None:
    if marker.lower() == "origin":
        # The name is not shown. The marker would be replaced by the Origin.
        raise ValueError("the marker header of the operation must not be Origin")
    taken = {marker.lower(), "origin"}
    if any(name.lower() in taken for name in headers):
        # The names are not shown, as the headers belong to the caller.
        raise ValueError(
            "the headers of the operation must not hold the web UI headers"
        )


def _check_headers(headers: Mapping[str, str]) -> None:
    for name, value in headers.items():
        if not (_HEADER_NAME.fullmatch(name) and _HEADER_VALUE.fullmatch(value)):
            # Neither is shown, as a header can hold a secret.
            raise ValueError("a request header has an invalid name or value")


def _check_query(query: Mapping[str, str]) -> None:
    with suppress(UnicodeError):
        for name, value in query.items():
            name.encode()
            value.encode()
        return
    # The suppressed error holds the text.
    raise ValueError("the query cannot be encoded")


def _timeout(config: ClientConfig, operation: Operation[object]) -> float:
    if operation.timeout is not None:
        return operation.timeout
    return config.upload_timeout if operation.files else config.timeout


def request_arguments(
    config: ClientConfig, operation: Operation[object]
) -> RequestArguments:
    """Return what is sent for an operation, the same for every attempt.

    A multipart body is built here, once, so that every attempt sends the same
    bytes and the size check counts them. What httpx cannot send raises
    ``ValueError`` without showing it.
    """
    check_web_ui(config, operation)
    _check_query(operation.query)
    headers = dict(operation.headers)
    if operation.web_ui_header is not None:
        _check_web_ui_conflict(headers, operation.web_ui_header)
        headers.update(_web_ui_headers(config, operation.web_ui_header))
    content = None
    if operation.json_body is not UNSET:
        content = encode_json(operation.json_body)
        headers["Content-Type"] = "application/json"
    elif operation.content is not None:
        content = operation.content.data
        headers["Content-Type"] = operation.content.content_type
    elif operation.files:
        content, headers["Content-Type"] = encode_multipart(operation.files)
    credentials = None
    if operation.bearer is not None:
        # The only authentication of the request: the login of the client is
        # not sent to a host that is shown the pairing key.
        headers["Authorization"] = "Bearer " + operation.bearer.get_secret_value()
    else:
        credentials = operation.auth if operation.auth is not None else config.auth
    _check_headers(headers)
    return RequestArguments(
        method=operation.method,
        url=config.base_url + operation.path,
        params=operation.query or None,
        content=content,
        headers=headers,
        auth=None if credentials is None else _http_auth(credentials),
        timeout=_timeout(config, operation),
    )


def retry_delay(
    config: ClientConfig,
    retries: int,
    status: int,
    headers: Mapping[str, str],
    content: bytes,
) -> float | None:
    """Return the seconds to wait before a request is sent again.

    Only a busy clock is asked again, as it has not done anything yet. ``None``
    means that the answer is final. ``retries`` counts the earlier retries.
    """
    if status != 503 or retries >= config.max_retries:
        return None
    if not isinstance(error_from_answer(status, content), DeviceBusyError):
        return None
    seconds = headers.get("Retry-After", "").strip()
    if not (seconds.isascii() and seconds.isdigit()):
        return _DEFAULT_RETRY_DELAY
    # float, as int refuses very long numbers.
    return min(float(seconds), _MAXIMUM_RETRY_DELAY)


def _without_request(error: httpx.RequestError, text: str) -> httpx.RequestError:
    # A transport can raise its own subclass, which may need more arguments.
    with suppress(Exception):
        return type(error)(text)
    base = next(
        kind
        for kind in type(error).__mro__
        if kind.__module__ == "httpx" and issubclass(kind, httpx.RequestError)
    )
    return base(text)


def request_failure(
    operation: Operation[object], error: httpx.RequestError
) -> AwtrixError:
    """Return the exception for a request that got no readable answer.

    Its cause is a copy of the error of httpx. The original holds the request,
    with the credentials and the body, so it must not be kept. If the class of
    the error cannot be copied, the copy has the nearest class of httpx.
    """
    # The text of a protocol error can quote the data that was transferred.
    detail = (
        "the connection closed early or the data is not valid HTTP"
        if isinstance(error, httpx.ProtocolError)
        else str(error)
    )
    kind: type[AwtrixError] = ConnectionFailed
    if isinstance(error, httpx.TimeoutException):
        kind = RequestTimeout
    elif isinstance(error, httpx.DecodingError):
        kind = InvalidResponseError
    message = f"{operation.method} {operation.path} failed ({type(error).__name__})"
    # Some errors of the network come without a text.
    failure = kind(f"{message}: {detail}" if detail else message)
    failure.__cause__ = _without_request(error, detail)
    return failure


def no_cookies() -> CookieJar:
    """Return a cookie jar that stays empty, so that nothing is sent back."""
    return CookieJar(DefaultCookiePolicy(allowed_domains=[]))


def drop_location(response: httpx.Response) -> None:
    """Remove the target of a redirect from an answer.

    Redirects are not followed, but httpx still reads the target. One that it
    cannot read would raise another error than that of the answer.
    """
    response.headers.pop("Location", None)


def log_answer(operation: Operation[object], status: int) -> None:
    """Log that a request was answered. Headers and bodies are never logged."""
    _LOGGER.debug("%s %s answered %d", operation.method, operation.path, status)
