"""The apps that a clock lists."""

from pydantic import Field

from awtrixng.models.base import ResponseModel


class ScriptErrorInfo(ResponseModel):
    """The error that stopped a script or a module.

    ``line`` and ``hook`` are ``None`` when the clock did not send them. A module
    never has a ``hook``. Not seen on ``awtrix-linux``, so this follows the
    documentation of the firmware.
    """

    message: str
    line: int | None = None
    hook: str | None = None


class ScriptRequirement(ResponseModel):
    """A script or module that another script asks for to run on the same display.

    ``hub`` is the ID in the AWTRIX Hub, if the request gave one. ``missing`` is
    true while nothing installed has the name.
    """

    name: str
    hub: str | None = None
    missing: bool | None = None


class ScriptNeed(ResponseModel):
    """A capability of the display that a script asks for.

    ``name`` is the dotted path of a flag in the capabilities of the clock.
    ``missing`` is true if the clock lacks that flag. This is only a hint: the
    script is installed and started in any case.
    """

    name: str
    missing: bool | None = None


class ScriptDisplayRequirement(ResponseModel):
    """The smallest display that a script asks for, and whether this one is big enough."""

    width: int | None = None
    height: int | None = None
    fits: bool | None = None


class ScriptMeta(ResponseModel):
    """What the header of a script or a module declares about it.

    The header is the comment at the top of the source. The clock lists it for
    scripts. The upstream documentation disagrees with itself on modules, as
    one part names scripts only and another scripts and modules, so the model
    accepts it for both. It was not seen on ``awtrix-linux``, so the fields
    follow the documentation of the firmware and are checked against mocks only.
    A text the header lacks is an empty string. ``display`` is ``None`` for a
    script that runs on any display.
    """

    name: str | None = None
    desc: str | None = None
    author: str | None = None
    version: str | None = None
    icons: list[str] | None = None
    requires: list[ScriptRequirement] | None = None
    needs: list[ScriptNeed] | None = None
    display: ScriptDisplayRequirement | None = None


class AppInfo(ResponseModel):
    """An entry of the list of the apps of a clock.

    Only ``name`` is always sent. ``None`` in any other field means that the
    clock did not send it: ``model_fields_set`` tells these apart from a ``null``
    that was sent, which is what ``origin`` and ``slot`` use. ``enabled``,
    ``in_loop`` and ``present`` are independent of each other.

    ``awtrix-linux`` sent these fields:

    - A built-in app: ``name``, ``enabled``, ``in_loop``, ``slot``, ``present``,
      ``origin`` as ``"builtin"`` and ``config`` as true.
    - A pushed app: the same without ``config``, and ``origin`` as ``"pushed"``.
      ``icon`` came only if the icon was not empty. A pushed app with the name of a
      built-in app replaced its entry.
    - A name that the order held for an app that is gone, or never was: ``origin``
      as ``None``, ``present`` false and ``in_loop`` false.

    ``slot`` is the place in the order that was set and ``None`` for an app that is
    not in it. Entries of scripts and modules carry more fields (``error``,
    ``meta``, ``skipped``, ``headless``, ``ondemand``), and a module has few of
    the others, with ``import_name`` for ``import``. These were not seen on
    ``awtrix-linux`` and follow the documentation of the firmware. ``error`` is
    ``None`` when the script works, with or without a ``null`` sent.
    """

    name: str
    enabled: bool | None = None
    in_loop: bool | None = None
    slot: int | None = None
    present: bool | None = None
    origin: str | None = None
    import_name: str | None = Field(default=None, alias="import")
    icon: str | None = None
    skipped: bool | None = None
    headless: bool | None = None
    ondemand: bool | None = None
    config: bool | None = None
    error: ScriptErrorInfo | None = None
    meta: ScriptMeta | None = None
