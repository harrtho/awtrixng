"""A transport that keeps the hardware tests from sending anything dangerous.

It wraps the transport of httpx and is passed to the clients, so it sits below
the library and no test can go around it. A request that it refuses raises
``RefusedRequestError`` before one byte is sent.

The rules, in this order:

1. The path is normalized: percent-encoding is decoded, case is ignored, the
   query is dropped, and repeated slashes, trailing slashes and dot segments
   are resolved.
2. A path outside of the API of the library, or one that names something that
   cannot be undone, is always refused, with every option.
3. Reading (GET and HEAD) is then allowed for the GET routes of
   ``tests/routes.py`` only.
4. Anything else needs ``writes`` and a route from ``tests/routes.py`` that is
   known to be reversible.
"""

import json
import re
from collections.abc import Iterator
from typing import Final
from urllib.parse import unquote

import httpx

from tests.routes import ROUTES

# The features of tests/routes.py that change the clock and can be undone. A new
# route that changes something is not allowed until it is added here or to
# REFUSED_FEATURES.
REVERSIBLE_FEATURES: Final = frozenset(
    {"F10", "F11", "F12", "F14", "F15", "F16", "F18", "F19", "F20", "F22", "F23", "F24"}
)
# Changes that are decided against: F17 dismisses the notification that is shown,
# which can be one of the owner.
REFUSED_FEATURES: Final = frozenset({"F17"})
# Apps and notifications of the tests have this prefix, and no others may be
# pushed, deleted or dismissed. The path is lower case when it is compared.
NAME_PREFIX: Final = "awtrixng-hw-"
# The routes whose bodies are read: they carry what is shown and played.
_BODY_FEATURES: Final = frozenset({"F16", "F19"})
# A key of these in a body would make a noise or wake the clock up.
_FORBIDDEN_KEYS: Final = frozenset({"sound", "wakeup"})
_OVERRIDE_HEADERS: Final = frozenset(
    {
        "x-http-method-override",
        "x-http-method",
        "x-method-override",
        "x-original-method",
    }
)
# A body in another coding could not be read by the check of its keys.
_CODING_HEADERS: Final = frozenset({"content-encoding", "transfer-encoding"})
READ_METHODS: Final = frozenset({"GET", "HEAD"})

_KNOWN_PREFIXES: Final = ("/api/v1/",)
_KNOWN_PATHS: Final = frozenset({"/version"})
# Names of things that cannot be undone, or that concern secrets or the system.
# Any path with one of them in it is refused, as a substring, so the name of an
# app or a notification of a test must not contain one either.
_FORBIDDEN_WORDS: Final = (
    "reboot",
    "restart",
    "reset",
    "factory",
    "firmware",
    "update",
    "upload",
    "ota",
    "restore",
    "backup",
    "system",
    "settings",
    "secret",
    "script",
    "wifi",
    "login",
    "password",
)
_MAX_DECODINGS: Final = 5


class RefusedRequestError(Exception):
    """A hardware test tried to send a request that is not allowed."""


def normalize_path(raw_path: bytes | str) -> str:
    """Return the path of a request in the form that the rules are applied to.

    ``raw_path`` may hold a query, which is dropped. ``ValueError`` is raised for
    a path that cannot be read safely: one that is encoded more than a few times
    over, or that holds a control character.
    """
    text = (
        raw_path.decode("ascii", "replace") if isinstance(raw_path, bytes) else raw_path
    )
    path = text.split("?", 1)[0].split("#", 1)[0]
    for _ in range(_MAX_DECODINGS):
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    else:
        raise ValueError("the path is encoded too often")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        raise ValueError("the path holds a control character")
    segments: list[str] = []
    for segment in path.replace("\\", "/").casefold().split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if segments:
                segments.pop()
            continue
        segments.append(segment)
    return "/" + "/".join(segments)


# What a name in braces stands for. A name is limited to the prefix of the tests.
_PLACEHOLDERS: Final = {"{id}": "[0-9]+", "{name}": f"{re.escape(NAME_PREFIX)}[^/]+"}


def _template_pattern(path: str) -> re.Pattern[str]:
    pattern = re.escape(path.casefold())
    for placeholder, expression in _PLACEHOLDERS.items():
        pattern = pattern.replace(re.escape(placeholder), expression)
    return re.compile(pattern)


# What a request may read, and what it may change, from the table of routes.
_READ_ROUTES: Final = tuple(
    _template_pattern(route.path) for route in ROUTES if route.method == "GET"
)
_WRITE_ROUTES: Final = tuple(
    (route.method, _template_pattern(route.path), route.feature)
    for route in ROUTES
    if route.method not in READ_METHODS and route.feature in REVERSIBLE_FEATURES
)


def _refuse(method: str, path: str, why: str) -> RefusedRequestError:
    return RefusedRequestError(f"{method} {path}: refused, {why}")


class _Object(list[tuple[str, object]]):
    """A JSON object as the list of all its pairs, so that no key is lost."""


def _refuse_constant(name: str) -> object:
    raise ValueError(f"{name} is not JSON")


def _keys(body: object) -> Iterator[str]:
    """Yield every key of the objects in a JSON value, repeated ones too."""
    pending = [body]
    while pending:
        value = pending.pop()
        if isinstance(value, _Object):
            for key, member in value:
                yield key
                pending.append(member)
        elif isinstance(value, list):
            pending.extend(value)


def _check_body(request: httpx.Request, method: str, path: str, feature: str) -> None:
    """Refuse a body that asks for a sound or for waking the clock up.

    The body must be an object, or for the push of a list of apps (F19) an array
    of objects. Anything else, such as ``null``, a number or ``NaN``, is refused.
    """
    try:
        body = json.loads(
            request.content,
            object_pairs_hook=_Object,
            parse_constant=_refuse_constant,
        )
        found = {key.casefold() for key in _keys(body)}
    except (httpx.RequestNotRead, ValueError):
        raise _refuse(method, path, "the body is not JSON that can be read") from None
    objects = isinstance(body, _Object) or (
        feature == "F19"
        and isinstance(body, list)
        and bool(body)
        and all(isinstance(item, _Object) for item in body)
    )
    if not objects:
        raise _refuse(method, path, "the body is not an object")
    if found & _FORBIDDEN_KEYS:
        raise _refuse(method, path, "the body asks for a sound or a wake-up")


def check_request(request: httpx.Request, *, writes: bool) -> None:
    """Raise ``RefusedRequestError`` unless the request may be sent."""
    method = request.method.upper()
    try:
        path = normalize_path(request.url.raw_path)
    except ValueError as error:
        raise RefusedRequestError(f"{method}: refused, {error}") from None
    if path not in _KNOWN_PATHS and not path.startswith(_KNOWN_PREFIXES):
        raise _refuse(method, path, "not a path of the API")
    if any(word in path for word in _FORBIDDEN_WORDS):
        raise _refuse(method, path, "it cannot be undone")
    if any(name.casefold() in _OVERRIDE_HEADERS for name in request.headers):
        raise _refuse(method, path, "the method is overridden by a header")
    if any(name.casefold() in _CODING_HEADERS for name in request.headers):
        raise _refuse(method, path, "the body has a coding that is not read")
    if method in READ_METHODS:
        # A body could hide another request from the check.
        try:
            has_body = bool(request.content)
        except httpx.RequestNotRead:
            has_body = True
        if has_body:
            raise _refuse(method, path, "a read has a body")
        if not any(pattern.fullmatch(path) for pattern in _READ_ROUTES):
            raise _refuse(method, path, "not a route to use")
        return
    if not writes:
        raise _refuse(method, path, "only reading is allowed")
    for allowed, pattern, feature in _WRITE_ROUTES:
        if method == allowed and pattern.fullmatch(path):
            if feature in _BODY_FEATURES:
                _check_body(request, method, path, feature)
            return
    raise _refuse(method, path, "not a route to use")


class SafeTransport(httpx.BaseTransport):
    """Checks every request before the wrapped transport sees it."""

    def __init__(self, inner: httpx.BaseTransport, *, writes: bool) -> None:
        self._inner = inner
        self._writes = writes

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        check_request(request, writes=self._writes)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class SafeAsyncTransport(httpx.AsyncBaseTransport):
    """Checks every request before the wrapped transport sees it."""

    def __init__(self, inner: httpx.AsyncBaseTransport, *, writes: bool) -> None:
        self._inner = inner
        self._writes = writes

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        check_request(request, writes=self._writes)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def safe_transport(*, writes: bool) -> SafeTransport:
    """Return a transport that sends over the network, within the rules."""
    return SafeTransport(httpx.HTTPTransport(), writes=writes)


def safe_async_transport(*, writes: bool) -> SafeAsyncTransport:
    """Return an asynchronous transport that sends over the network."""
    return SafeAsyncTransport(httpx.AsyncHTTPTransport(), writes=writes)
