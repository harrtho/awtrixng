"""Requests about the icons of the clock: renaming them and their hub links."""

from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import Operation, parse_ok
from awtrixng._requests.files import _is_text_for_the_wire
from awtrixng.models.base import ResponseModel
from awtrixng.models.icon_origins import IconOrigin

_RENAME_PATH: Final = "/api/v1/icons/rename"
_ORIGINS_PATH: Final = "/api/v1/icons/origins"
# What the clock takes as the body that saves a link, in bytes of the encoded
# JSON. Seen on awtrix-linux: 1024 bytes were taken, 1025 were refused with 413.
_ORIGIN_BODY_LIMIT: Final = 1024


class _IconOriginsAnswer(ResponseModel):
    # Required, so that an unrelated answer never reads as an empty list.
    icons: list[IconOrigin]


def _parse_origins(
    status: int, headers: Mapping[str, str], content: bytes
) -> list[IconOrigin]:
    return _IconOriginsAnswer.model_validate_json(content).icons


def rename_icon(old: str, new: str) -> Operation[None]:
    """Rename the icon ``old`` to ``new``, both with the extension (``mail.gif``).

    The body is always exactly ``{"from": old, "to": new}``. The clock moves the
    link of the icon to its hub along with the file, and it answers 200 also if
    both names are the same. What refers to the old name, such as an app, a
    notification or a script, is not changed and shows no icon afterwards: this
    library cannot find those.

    ``ValueError`` is raised for a name that is no text or cannot be written as
    UTF-8; the message never holds the name. The form of a name is left to the
    clock (1 to 32 letters, digits, underscores or hyphens followed by ``.gif``
    or ``.jpg``, and ``new`` keeps the extension of ``old``). It refuses a name
    that does not fit with 400 (``BadRequestError``, the field ``from`` or
    ``to`` is named in the answer), a missing icon with 404 (``NotFoundError``)
    and a name that is taken with 409 (``ConflictError``). On awtrix-linux a name
    counted as taken also when an icon with the same name part and the other
    extension existed, a changed extension was refused with 400 (code
    ``invalidName``, message ``extension must stay``, field ``to``), and a
    change of the case alone was accepted. A failing disk is answered with 500,
    raised as ``ApiError``, and the icon keeps its name.
    """
    return Operation(
        method="POST",
        path=_RENAME_PATH,
        json_body={
            "from": _is_text_for_the_wire(old, "a name"),
            "to": _is_text_for_the_wire(new, "a name"),
        },
        parse=parse_ok,
    )


def list_icon_origins() -> Operation[list[IconOrigin]]:
    """Read the links of the icons to their hubs, in the order of the clock.

    The answer must hold the key ``icons``, otherwise ``InvalidResponseError``
    is raised, and an empty list is a valid answer. According to the upstream
    documentation the list holds at most 64 links and leaves out links to icons
    that no longer exist. A stored link that cannot be read is answered with
    500, raised as ``ApiError``. This only reads.
    """
    return Operation(method="GET", path=_ORIGINS_PATH, parse=_parse_origins)


def set_icon_origin(name: str, hub: str, slug: str, sha256: str) -> Operation[None]:
    """Save the link of the icon ``name`` to ``hub``, ``slug`` and ``sha256``.

    The body is always exactly the four keys ``name``, ``hub``, ``slug`` and
    ``sha256``, in this order, and it must not be larger than 1024 bytes once it
    is encoded. A larger one is refused here with ``PayloadTooLargeError``,
    before anything is sent, as the clock answers 413 for it. An earlier link of
    the icon is replaced as a whole, so the request can be repeated.

    ``ValueError`` is raised for a value that is no text or cannot be written as
    UTF-8; the message never holds the value. The form of the values is left to
    the clock, which refuses what does not fit with 400 (``BadRequestError``): on
    awtrix-linux the name had to be that of a ``.gif`` or ``.jpg`` file, the
    hub an ``https://`` address that ends in ``/icons/``, the slug 1 to 32 of the
    characters ``a-z``, ``0-9``, ``_`` and ``-``, and the checksum 64 lower case
    hexadecimal digits. Every value that it accepted was stored as it was sent. This
    library never computes the checksum: it is the checksum of the local file at
    the time of the call, and the caller is responsible for it. A file that is
    uploaded over the icon later keeps the link and its old checksum. An icon
    that does not exist is answered with 404 (``NotFoundError``), a full store
    with 507 (``InsufficientStorageError``) and a failing disk with 500, raised
    as ``ApiError``.
    """
    return Operation(
        method="PUT",
        path=_ORIGINS_PATH,
        json_body={
            "name": _is_text_for_the_wire(name, "a name"),
            "hub": _is_text_for_the_wire(hub, "a hub"),
            "slug": _is_text_for_the_wire(slug, "a slug"),
            "sha256": _is_text_for_the_wire(sha256, "a checksum"),
        },
        parse=parse_ok,
        body_limit=_ORIGIN_BODY_LIMIT,
    )


def delete_icon_origin(name: str) -> Operation[None]:
    """Remove the link of the icon ``name`` to its hub. The icon itself stays.

    The request is a real ``DELETE`` with the name as the query parameter
    ``name`` and no body. The clock answers 200 also if the icon has no link and
    if it does not exist, so the request can be repeated.

    ``ValueError`` is raised for a ``name`` that is no text or cannot be written
    as UTF-8; the message never holds the name. A name that does not fit is
    refused by the clock with 400 (``BadRequestError``). A failing disk is
    answered with 500, raised as ``ApiError``, and the link is kept. The query is
    part of the URL, which the logger of the HTTP library writes.
    """
    return Operation(
        method="DELETE",
        path=_ORIGINS_PATH,
        query={"name": _is_text_for_the_wire(name, "a name")},
        parse=parse_ok,
    )
