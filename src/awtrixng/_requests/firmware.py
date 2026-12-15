"""The request that uploads a firmware."""

from typing import Final

from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    parse_ok,
    require_confirmation,
)

_PATH: Final = "/update"
_FIELD: Final = "firmware"
# The clock decides by the content, and takes any type.
_CONTENT_TYPE: Final = "application/octet-stream"
_ACTION: Final = "Installing a firmware"


def require_firmware_confirmation(confirm: object) -> None:
    """Raise ``ConfirmationRequiredError`` unless ``confirm`` is ``True`` itself.

    This is what ``update_firmware`` checks first. It is a function of its own so
    that a caller can ask the question before it reads the state of the clock or
    a file.
    """
    require_confirmation(confirm, _ACTION)


def check_firmware_name(filename: str) -> str:
    """Return the name that a firmware is sent under, after it has been checked.

    ``ValueError`` is raised for a name that is no text, is empty, holds a
    control character, a quote or a backslash, or cannot be written as UTF-8. The
    message never holds the name.
    """
    if not isinstance(filename, str):
        raise ValueError(  # noqa: TRY004
            f"filename must be a str, not {type(filename).__name__}"
        )
    # The name is checked as it is sent, without a copy of the data.
    encode_multipart([FilePart(_FIELD, filename, b"", _CONTENT_TYPE)])
    return filename


def update_firmware(
    data: bytes | bytearray | memoryview, filename: str, *, confirm: bool = False
) -> Operation[None]:
    """Upload the firmware ``data``, which the clock installs and restarts into.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True``
    itself. The body is multipart with one file in the field ``firmware`` that is
    called ``filename`` and has the type ``application/octet-stream``. The
    request has no query. The body is built in memory: while it is sent,
    ``bytes`` are held twice and ``bytearray`` and ``memoryview`` data three
    times. The size is not limited here, and the timeout of an upload applies.

    The answer must say ``{"ok":true}``, and may say more, such as that the
    update is being applied. An upload changes the clock and may restart it, so
    the cached capabilities are dropped once the request has been sent, whether
    it succeeds or not.

    ``ValueError`` is raised for ``data`` that is no ``bytes``, ``bytearray`` or
    ``memoryview``, and for a ``filename`` that is no text or cannot be sent as
    the name of a file. The messages never hold the values. Nothing about the
    content or the name is checked against the clock here.
    """
    require_firmware_confirmation(confirm)
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    check_firmware_name(filename)
    return Operation(
        method="POST",
        path=_PATH,
        files=(FilePart(_FIELD, filename, bytes(data), _CONTENT_TYPE),),
        parse=parse_ok,
        body_limit=BodyLimit.NONE,
        drops_capabilities=True,
    )
