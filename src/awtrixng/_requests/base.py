"""What a request consists of and how its answer is read.

Nothing here does I/O, so both clients use it.
"""

import json
import re
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from enum import Enum
from typing import Final, Generic, TypeAlias, TypeVar
from urllib.parse import quote

from pydantic import SecretStr, TypeAdapter

from awtrixng._requests.errors import error_from_answer
from awtrixng.exceptions import (
    AwtrixError,
    ConfirmationRequiredError,
    InvalidResponseError,
)
from awtrixng.models.base import UNSET, ResponseModel

_T = TypeVar("_T")
# An operation only returns its result, so Operation[str] is an Operation[object].
_T_co = TypeVar("_T_co", covariant=True)
_ModelT = TypeVar("_ModelT", bound=ResponseModel)

# Reads the status, headers and body of a successful answer. It raises
# ValueError if they are not as expected.
Parser: TypeAlias = Callable[[int, Mapping[str, str], bytes], _T]
# Reads an error answer that needs more than the usual mapping. It returns None
# to leave the answer to that mapping.
ErrorHook: TypeAlias = Callable[[int, Mapping[str, str], bytes], AwtrixError | None]


class BodyLimit(Enum):
    """The size limit of a request body, if it is not a number of bytes."""

    # The limit that depends on the platform of the clock.
    PLATFORM = "PLATFORM"
    # No check, as the clock tells the size that it takes or it cannot be known.
    NONE = "NONE"


_SUCCESS: Final = frozenset({200})
# A slash, then visible ASCII characters without those that start a query or a
# fragment.
_PATH: Final = re.compile(r"/(?:(?![?#])[!-~])*")
# The name of a marker header of the web UI: a header name that starts with
# X-Awtrix- in any case and goes on with at least one character of a token. The
# case is folded for ASCII only, as the Kelvin sign K (U+212A) and the long s
# (U+017F) would otherwise match k and s, which are no letters of a header name.
_MARKER: Final = re.compile(
    r"x-awtrix-[!#$%&'*+.^_`|~0-9a-z-]+", re.IGNORECASE | re.ASCII
)


@dataclass(frozen=True)
class BasicAuth:
    """A user name and password for HTTP Basic authentication."""

    username: str
    password: SecretStr


@dataclass(frozen=True)
class RawContent:
    """A request body that is sent as it is."""

    data: bytes = field(repr=False)
    content_type: str


@dataclass(frozen=True)
class FilePart:
    """A file in a multipart request body."""

    field_name: str
    filename: str
    content: bytes = field(repr=False)
    content_type: str = "application/octet-stream"


@dataclass(frozen=True)
class Requirement:
    """What a clock must offer for a feature: a platform and capability flags.

    The clock needs one of the platforms and all of the flags. An empty set asks
    for nothing. Flags are named as in the answer of the clock, with a dot before
    a flag in a nested object, such as ``"audio.clip"``.
    """

    feature: str
    platforms: frozenset[str] = frozenset()
    flags: frozenset[str] = frozenset()


@dataclass(frozen=True, kw_only=True)
class Operation(Generic[_T_co]):
    """A request to the clock and the way to read its answer.

    ``path`` is already encoded, see ``quote_segment``. It starts with ``/``, has
    no query and no ``.`` or ``..`` segments. At most one of ``json_body``,
    ``content`` and ``files`` gives the body; more than one raises ``ValueError``.
    ``bearer`` and ``auth`` exclude each other, and ``bearer`` excludes an
    Authorization header in ``headers``, in any case of its name. A ``ValueError``
    for a ``bearer`` that is not a ``SecretStr`` of a text that is not empty, or
    for such a conflict, shows no value and no header name. Values that can hold
    secrets are left out of ``repr``.
    """

    method: str
    path: str
    parse: Parser[_T_co]
    query: Mapping[str, str] = field(default_factory=dict, repr=False)
    # Any value that can be written as JSON, also None and a bare bool.
    json_body: object = field(default=UNSET, repr=False)
    content: RawContent | None = None
    files: tuple[FilePart, ...] = ()
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)
    # Used instead of the credentials of the client.
    auth: BasicAuth | None = None
    # A pairing key that is sent as ``Authorization: Bearer <key>``, and nothing
    # else is sent for authentication, not even the login of the client. It is
    # read once, when the request is built. It excludes ``auth`` and an
    # Authorization header.
    bearer: SecretStr | None = field(default=None, repr=False)
    success: frozenset[int] = _SUCCESS
    map_error: ErrorHook | None = None
    requires: Requirement | None = None
    # Further requirements, checked in order after ``requires``. The first one
    # that the clock does not meet names the error, see ``requirements``.
    also_requires: tuple[Requirement, ...] = ()
    # Set for a request after which the clock may offer something else, such as
    # one that restarts it. The cached capabilities are dropped once it has been
    # sent, whether it succeeds or not, as it may have been carried out anyway.
    drops_capabilities: bool = False
    # How large the body may be, checked before the request is sent. A number is
    # a limit in bytes for every clock. Raw and multipart bodies must not keep
    # the default, which is meant for JSON. For ``files`` the limit counts the
    # whole encoded body, with its framing.
    body_limit: BodyLimit | int = BodyLimit.PLATFORM
    # Used instead of the timeout of the client, in seconds. Without it, a request
    # with ``files`` uses the upload timeout of the client.
    timeout: float | None = None
    # The header of the web UI that the route needs, if it needs one. It is the
    # marker of the route and starts with X-Awtrix-, so it can be neither Origin
    # nor a header that the transport sets.
    web_ui_header: str | None = None

    def __post_init__(self) -> None:
        # The path is put behind the host in a URL. Without a slash it can name
        # another host, which would get the credentials, and httpx resolves
        # "." and ".." segments.
        if _PATH.fullmatch(self.path) is None or {".", ".."} & set(
            self.path.split("/")
        ):
            raise ValueError(
                "a path must start with / and be encoded, "
                "without a query and without . or .. segments"
            )
        sources = (
            self.json_body is not UNSET,
            self.content is not None,
            bool(self.files),
        )
        if sum(sources) > 1:
            raise ValueError(
                "at most one of json_body, content and files can be the body"
            )
        if not isinstance(self.body_limit, BodyLimit) and (
            type(self.body_limit) is not int or self.body_limit <= 0
        ):
            raise ValueError("a body limit must be a BodyLimit or a positive int")
        self._check_bearer()
        # The name is not shown, as the transport sends the marker with the value 1.
        if self.web_ui_header is not None and (
            type(self.web_ui_header) is not str
            or _MARKER.fullmatch(self.web_ui_header) is None
        ):
            raise ValueError(
                "a web UI header must be a header name that starts with X-Awtrix-"
            )

    def _check_bearer(self) -> None:
        if self.bearer is None:
            return
        if type(self.bearer) is not SecretStr or not isinstance(
            self.bearer.get_secret_value(), str
        ):
            raise ValueError("a bearer key must be a SecretStr")
        if not self.bearer.get_secret_value():
            raise ValueError("a bearer key must not be empty")
        if self.auth is not None:
            raise ValueError("an operation takes a bearer key or a login, not both")
        if any(name.casefold() == "authorization" for name in self.headers):
            # The name is not shown, as it belongs to the caller.
            raise ValueError(
                "an operation with a bearer key sets no Authorization header"
            )

    @property
    def requirements(self) -> tuple[Requirement, ...]:
        """Return ``requires`` and ``also_requires``, in the order of the checks."""
        first = () if self.requires is None else (self.requires,)
        return (*first, *self.also_requires)


def require_confirmation(confirm: object, action: str) -> None:
    """Raise ``ConfirmationRequiredError`` unless ``confirm`` is ``True``.

    Only ``True`` itself confirms: ``1``, ``"yes"`` and ``None`` do not. A
    builder of a destructive request calls this first, so that nothing is sent
    without the confirmation. ``action`` says what would be done, such as
    ``"Resetting the settings"``. The message names it and ``confirm=True`` and
    holds no data of the clock.
    """
    if confirm is not True:
        raise ConfirmationRequiredError(f"{action} needs confirm=True")


def quote_segment(segment: str) -> str:
    """Return a text encoded as one segment of a path.

    ``.`` and ``..`` stay as they are. An ``Operation`` rejects them.
    """
    return quote(segment, safe="")


def encode_json(value: object) -> bytes:
    """Return a request body as compact UTF-8 JSON."""
    with suppress(TypeError, ValueError, RecursionError):
        text = json.dumps(
            value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        return text.encode()
    # The suppressed error can hold the whole body, secrets included.
    raise ValueError("the request body cannot be written as JSON")


def read_answer(
    operation: Operation[_T], status: int, headers: Mapping[str, str], content: bytes
) -> _T:
    """Return the result of an operation, or raise the error of its answer.

    A successful answer that cannot be read raises ``InvalidResponseError``.
    """
    if status not in operation.success:
        error: AwtrixError | None = None
        if operation.map_error is not None:
            with suppress(ValueError, RecursionError):
                error = operation.map_error(status, headers, content)
        if error is None:
            error = error_from_answer(status, content)
        raise error
    with suppress(ValueError, RecursionError):
        return operation.parse(status, headers, content)
    # Raised outside of a handler, because errors of pydantic and of the decoders
    # hold the answer, which can contain secrets.
    raise InvalidResponseError(
        f"{operation.method} {operation.path}: "
        f"the answer with status {status} is not valid"
    )


def parse_ok(status: int, headers: Mapping[str, str], content: bytes) -> None:
    """Check an answer that only reports success with ``{"ok": true}``."""
    answer = json.loads(content)
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        raise ValueError("expected an object in which ok is true")


def parse_text(status: int, headers: Mapping[str, str], content: bytes) -> str:
    """Return a plain text answer, which is UTF-8."""
    return content.decode()


def parse_bytes(status: int, headers: Mapping[str, str], content: bytes) -> bytes:
    """Return the body of an answer as it is, whatever its type and size."""
    return content


def model_parser(model: type[_ModelT]) -> Parser[_ModelT]:
    """Return the parser of a JSON object."""

    def parse(status: int, headers: Mapping[str, str], content: bytes) -> _ModelT:
        return model.model_validate_json(content)

    return parse


def list_parser(model: type[_ModelT]) -> Parser[list[_ModelT]]:
    """Return the parser of a JSON array of objects."""
    # mypy does not see that model is a type at runtime.
    adapter = TypeAdapter(list[model])  # type: ignore[valid-type]

    def parse(status: int, headers: Mapping[str, str], content: bytes) -> list[_ModelT]:
        return adapter.validate_json(content)

    return parse
