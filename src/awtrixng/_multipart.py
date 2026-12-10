"""The encoding of a ``multipart/form-data`` request body.

Nothing here does I/O. The body is built in memory, so that the same bytes are
sent again if a busy clock is asked again.
"""

import re
import secrets
from collections.abc import Callable, Sequence
from typing import Final

from awtrixng._requests.base import FilePart

# Tried before the encoder gives up, as a boundary is chosen at random.
_ATTEMPTS: Final = 16
# What a name may hold inside of quotes: no control character, quote or backslash.
# The content type of a part is visible ASCII with spaces.
_QUOTED: Final = re.compile(r'[^\x00-\x1f\x7f"\\]+')
_CONTENT_TYPE: Final = re.compile(r"[ -~]+")


def _new_boundary() -> str:
    return f"awtrixng-{secrets.token_hex(16)}"


def _quoted(kind: str, text: str) -> bytes:
    # The text is never shown, as a name can come from a file of the user.
    if _QUOTED.fullmatch(text) is None:
        raise ValueError(f"the {kind} of a file part cannot be sent")
    try:
        return text.encode()
    except UnicodeEncodeError:
        raise ValueError(f"the {kind} of a file part cannot be sent") from None


def _headers(part: FilePart) -> bytes:
    if _CONTENT_TYPE.fullmatch(part.content_type) is None:
        raise ValueError("the content type of a file part cannot be sent")
    return (
        b'Content-Disposition: form-data; name="'
        + _quoted("field name", part.field_name)
        + b'"; filename="'
        + _quoted("file name", part.filename)
        + b'"\r\nContent-Type: '
        + part.content_type.encode()
        + b"\r\n\r\n"
    )


def encode_multipart(
    parts: Sequence[FilePart], new_boundary: Callable[[], str] | None = None
) -> tuple[bytes, str]:
    """Return the body of a multipart request and its ``Content-Type``.

    Every part is a file with the framing of RFC 7578: CRLF after each line, and
    a final delimiter. A name, file name or content type with a control
    character, a quote or a backslash (the last two only in names) raises
    ``ValueError``, without showing it. The boundary comes from ``new_boundary``,
    which is a random one if it is left out, and is replaced as long as it
    occurs in the content of a part. Only the content is checked against it, not
    the names and content types, which cannot hold a line break. ``ValueError``
    is raised if there are no parts or no free boundary is found.
    """
    if not parts:
        raise ValueError("a multipart body needs at least one part")
    headers = [_headers(part) for part in parts]
    for _ in range(_ATTEMPTS):
        boundary = (new_boundary or _new_boundary)()
        marker = boundary.encode()
        if not any(marker in part.content for part in parts):
            break
    else:
        raise ValueError("no boundary was found that the content does not hold")
    chunks: list[bytes] = []
    for head, part in zip(headers, parts, strict=True):
        chunks += [b"--", marker, b"\r\n", head, part.content, b"\r\n"]
    chunks += [b"--", marker, b"--\r\n"]
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"
