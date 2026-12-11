"""The link of an icon on the clock to the icon hub that it came from."""

from awtrixng.models.base import ResponseModel


class IconOrigin(ResponseModel):
    """The link of one icon on the clock to the icon hub that it came from.

    ``name`` is the full file name of the icon, with its extension, such as
    ``mail.gif``. ``hub`` is the address of the icon hub, ``slug`` the name of the
    icon in that hub and ``sha256`` the checksum of the local file that the link
    was stored with. It is the value that was sent, not one that is computed now:
    on ``awtrix-linux`` a file that was uploaded over the icon kept the link and
    its old value, so it can be stale. A
    missing key and ``null`` both give ``None``; ``model_fields_set`` tells them
    apart.
    """

    name: str | None = None
    hub: str | None = None
    slug: str | None = None
    sha256: str | None = None
