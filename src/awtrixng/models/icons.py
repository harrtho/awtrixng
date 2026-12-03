"""Icons in the payload of an app or a notification."""

import base64
import os
from typing import Final, Literal, TypeAlias

from awtrixng.models.base import RequestModel

IconMode: TypeAlias = Literal["fixed", "pushOnce", "push"]

# An image that is larger is refused before it is encoded. This only guards the
# memory: the clock has limits for a request that are tighter than this one.
_MAX_IMAGE_BYTES: Final = 2 * 1024 * 1024


class PlacedIcon(RequestModel):
    """An extra icon at a position of its own."""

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
    with open(path, "rb") as file:
        return file.read(_MAX_IMAGE_BYTES + 1)


def icon_data_url(source: bytes | os.PathLike[str]) -> str:
    """Return a GIF or JPEG image as a data URL for the ``icon`` of a payload."""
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
