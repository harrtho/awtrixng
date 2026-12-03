"""Icons in the payload of an app or a notification."""

from typing import Literal, TypeAlias

from awtrixng.models.base import RequestModel

IconMode: TypeAlias = Literal["fixed", "pushOnce", "push"]


class PlacedIcon(RequestModel):
    """An extra icon at a position of its own."""

    icon: str
    x: int | None = None
    y: int | None = None
