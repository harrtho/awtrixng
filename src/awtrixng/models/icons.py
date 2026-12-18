"""Icons in the payload of an app or a notification."""

import base64
import os
from pathlib import Path
from typing import Final, Literal, TypeAlias

from awtrixng._reading import read_file
from awtrixng.models.base import RequestModel

IconMode: TypeAlias = Literal["fixed", "pushOnce", "push"]

# An image that is larger is refused before it is encoded. This only guards the
# memory: the clock has limits for a request that are tighter than this one.
_MAX_IMAGE_BYTES: Final = 2 * 1024 * 1024


class PlacedIcon(RequestModel):
    """An extra icon at a position of its own.

    ``icon`` is an icon ID or a data URL, as the icon of a payload. ``x`` and
    ``y`` are the pixels from the left and from the top edge of the display, and
    each is 0 if it is left out. The clock refuses a position outside -65535 to
    65535, so there is no check of it here. An ID with no file leaves out the
    icon. An empty ``icon`` is not checked either: the clock answers it with an
    error, and that answer is not silent, so it is left to the clock.
    """

    icon: str
    x: int | None = None
    y: int | None = None


def _image_type(data: bytes) -> Literal["gif", "jpeg"] | None:
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


def _read_file(path: str) -> bytes:
    # One byte more than the limit is enough to see that an image is too large.
    return read_file(Path(path), _MAX_IMAGE_BYTES + 1)


def icon_data_url(source: bytes | os.PathLike[str]) -> str:
    """Return an image as a data URL, which a payload takes as its ``icon``.

    ``source`` is the content of a GIF or JPEG image, or a path object, such as
    a ``pathlib.Path``, for a file that holds one. The kind is told from the
    first bytes and never from the name of a file. The result is a single line
    that starts with ``data:image/gif;base64,`` or ``data:image/jpeg;base64,``.

    A ``str`` raises ``TypeError``, as it could stand for a path, an icon ID or
    base64: wrap a path in ``Path``. A ``bytearray`` and a path of bytes raise
    ``TypeError`` too.
    ``ValueError`` is raised for any other kind of image, PNG included, and for
    more than 2 MiB, which only keeps a huge file from filling the memory. A
    file that cannot be read raises the ``OSError`` of the system, such as
    ``FileNotFoundError``, and a directory raises ``IsADirectoryError``.

    The picture itself is not looked at. Its size, whether it is whole and the
    limit of the clock for a request are not checked, so a cut-off image leads
    to a request that is accepted and an icon that is not shown. A JPEG should
    be 8 by 8 pixels, as the clock drops the rest of a larger one.
    """
    if isinstance(source, bytes):
        data = source
    elif isinstance(source, os.PathLike):
        path = os.fspath(source)
        if not isinstance(path, str):
            raise TypeError("the path must be a str path, not bytes")
        data = _read_file(path)
    else:
        raise TypeError(
            "the source must be bytes or a path object such as pathlib.Path, "
            f"not {type(source).__name__}"
        )
    if len(data) > _MAX_IMAGE_BYTES:
        raise ValueError(
            f"an image of more than {_MAX_IMAGE_BYTES} bytes cannot be sent"
        )
    kind = _image_type(data)
    if kind is None:
        if data.startswith(b"\x89PNG"):
            raise ValueError("PNG is not supported as an icon, convert it to GIF")
        raise ValueError("the image must be a GIF or a JPEG")
    return f"data:image/{kind};base64," + base64.b64encode(data).decode("ascii")
