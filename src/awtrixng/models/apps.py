"""The apps that a clock lists."""

from pydantic import Field, JsonValue, StrictBool, StrictFloat, StrictInt, StrictStr

from awtrixng.exceptions import ScriptError
from awtrixng.models.base import ResponseModel
from awtrixng.models.colors import MAX_PACKED_COLOR, Color


class ScriptErrorInfo(ResponseModel):
    """The error that stopped a script or a module.

    ``line`` and ``hook`` are ``None`` when the clock did not send them. A module
    never has a ``hook`` (documentation of the firmware). On ``awtrix-linux`` an
    error of a script had a ``message`` only, such as a script without a final
    ``return``, a ``message`` and a ``line``, such as a compile error, or a
    ``message``, a ``line`` and the ``hook`` ``setup``, for an error in the
    ``setup`` of a script. No error of a module was seen.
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


class BuiltinAppField(ResponseModel):
    """One setting of a built-in app, with its factory value and its value now.

    ``type`` is ``"bool"``, ``"select"``, ``"color"`` or ``"days"``. ``path``
    says where the value goes in a change: ``["weekdayBar", "show"]`` is
    ``{"weekdayBar": {"show": ...}}``, and ``key`` is that path joined by dots.
    ``options`` is sent for ``"select"`` only, and ``nullable`` for a color that
    may be ``null``, which stands for the global text color. ``group`` is the
    part of the form that the setting belongs to.

    ``default`` and ``value`` keep their JSON types: a ``bool`` stays a ``bool``,
    a ``select`` is an ``int`` or a ``str`` as its options are, a ``color`` is an
    ``int`` from 0 to 16777215 or ``None``, and ``days`` is a list of lowercase
    weekday names. Seen on ``awtrix-linux``, which sent each key of this model.
    """

    key: str
    type: str
    group: str | None = None
    path: list[str]
    nullable: bool | None = None
    options: list[JsonValue] | None = None
    default: JsonValue
    value: JsonValue

    def value_as_color(self) -> Color | None:
        """Return the value of a color setting as a ``Color``, or ``None`` for null.

        ``ValueError`` is raised if the setting is not a ``color`` or if the
        value is not a whole number from 0 to 16777215.
        """
        return self._color(self.value)

    def default_as_color(self) -> Color | None:
        """Return the factory value of a color setting as a ``Color``.

        ``None`` is returned for null. ``ValueError`` is raised as for
        ``value_as_color``.
        """
        return self._color(self.default)

    def _color(self, raw: JsonValue) -> Color | None:
        if self.type != "color":
            raise ValueError(f"the setting {self.key} is not a color")
        if raw is None:
            return None
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(  # noqa: TRY004
                f"the setting {self.key} does not hold a color number"
            )
        if not 0 <= raw <= MAX_PACKED_COLOR:
            raise ValueError(f"the color of the setting {self.key} is out of range")
        return Color.from_int(raw)


class BuiltinAppConfig(ResponseModel):
    """The settings of a built-in app, as the clock lists them.

    ``fields`` is empty for a built-in app without settings. Which settings
    there are depends on the clock and its profile. ``warnings`` was always
    empty on ``awtrix-linux``.
    """

    name: str
    fields: list[BuiltinAppField] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def field(self, key: str) -> BuiltinAppField:
        """Return the setting with this ``key``, such as ``"weekdayBar.show"``.

        ``KeyError`` is raised if the clock lists no such setting.
        """
        for candidate in self.fields:
            if candidate.key == key:
                return candidate
        raise KeyError(key)


class ScriptConfigField(ResponseModel):
    """One setting that a script offers, with its default and its value now.

    ``key`` is what the script reads with ``store.get`` and what a change sends.
    ``type`` is ``"bool"``, ``"text"``, ``"number"``, ``"slider"``, ``"select"``
    or ``"color"``; a type that is not known is kept as it is. ``label`` is the
    text of the author of the script, in whatever language. ``help``, ``unit``,
    ``group``, ``hint``, ``min``, ``max``, ``step``, ``maxlen`` and ``options``
    are ``None`` when the clock did not send them, and ``model_fields_set`` tells
    that from a ``null`` that was sent. ``hint`` is gray text for an empty box and
    is never sent back in a change.

    ``default`` and ``value`` keep their JSON types: a ``bool`` stays a ``bool``,
    a ``text`` and a ``select`` are a ``str``, a ``color`` is an ``int`` from 0 to
    16777215, and a ``number`` or a ``slider`` is an ``int`` or a ``float``. A
    ``number`` that was set to a large or fractional value came back as a
    ``float`` such as ``2147483647.0``. The value is whatever the script stored
    last, so it can differ from ``default`` without any change by a client.

    Seen on ``awtrix-linux``, which sent each key of this model, in the order of
    the model and without the keys that the declaration of the script did not
    give.
    """

    key: str
    type: str
    label: str
    help: str | None = None
    unit: str | None = None
    group: str | None = None
    hint: str | None = None
    min: int | float | None = None
    max: int | float | None = None
    step: int | float | None = None
    maxlen: int | None = None
    options: list[str] | None = None
    default: JsonValue
    value: JsonValue

    def value_as_color(self) -> Color:
        """Return the value of a color setting as a ``Color``.

        ``ValueError`` is raised if the setting is not a ``color`` or if the
        value is not a whole number from 0 to 16777215. The message names the
        key and never shows the value.
        """
        return self._color(self.value)

    def default_as_color(self) -> Color:
        """Return the default of a color setting as a ``Color``.

        ``ValueError`` is raised as for ``value_as_color``.
        """
        return self._color(self.default)

    def _color(self, raw: JsonValue) -> Color:
        if self.type != "color":
            raise ValueError(f"the setting {self.key} is not a color")
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(  # noqa: TRY004
                f"the setting {self.key} does not hold a color number"
            )
        if not 0 <= raw <= MAX_PACKED_COLOR:
            raise ValueError(f"the color of the setting {self.key} is out of range")
        return Color.from_int(raw)


class ScriptConfig(ResponseModel):
    """The settings that a script offers, as the clock lists them.

    ``fields`` is empty for a script that declares none, which the clock answers
    with 200. ``warnings`` holds the ``@config`` lines that the clock could not
    read, each starting with ``line`` and its number; such a line is skipped and
    is no field. The clock listed more than 12 fields and more than 12 options
    when the script declared them (seen on ``awtrix-linux``).
    """

    name: str
    fields: list[ScriptConfigField] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def field(self, key: str) -> ScriptConfigField:
        """Return the setting with this ``key``.

        ``KeyError`` is raised if the script offers no such setting.
        """
        for candidate in self.fields:
            if candidate.key == key:
                return candidate
        raise KeyError(key)


class SharedValue(ResponseModel):
    """A value that a script shares with the other scripts.

    ``owner`` is the name of the script that wrote it and ``key`` the key, which
    other scripts read as ``owner.key``. ``type`` is the type that the clock
    gives it: ``int``, ``real``, ``bool`` or ``string`` (upstream documentation;
    all four were seen on ``awtrix-linux``). It stays a plain ``str``, so a type
    that a newer firmware adds is kept. ``value`` has its own JSON type and is
    ``None`` for a ``real`` that is not finite, and also if the clock sent none.
    A ``real`` whose value is a whole number, such as 2.0, was written as ``2``
    by ``awtrix-linux``, so ``type`` and not the Python type of ``value`` tells
    whether the script shared a ``real``. ``age_ms`` is the number of
    milliseconds since the value was last written.
    """

    owner: str
    key: str
    type: str
    value: StrictBool | StrictInt | StrictFloat | StrictStr | None = None
    age_ms: int


class _ScriptWriteResult(ResponseModel):
    """What the clock answers to a write that starts a script: ``ok``, the name
    and the error of the script, if there is one.
    """

    ok: bool
    name: str
    error: ScriptErrorInfo | None = None

    def raise_for_error(self) -> None:
        """Raise ``ScriptError`` if the clock reported an error of the script.

        Nothing happens without an error. ``ok`` is not looked at.
        """
        if self.error is not None:
            raise ScriptError(self.error.message, self.error.line, self.error.hook)


class ConfigWriteResult(_ScriptWriteResult):
    """The answer to a change of the settings of an app.

    ``error`` is filled only for a script that failed to start with the new
    settings. ``awtrix-linux`` sent ``null`` for a built-in app.
    """


class ScriptResult(_ScriptWriteResult):
    """The answer to the installation of a script.

    A script with an ``error`` is installed all the same: the clock stores the
    source and keeps it after a restart (upstream documentation; on
    ``awtrix-linux`` a script that failed to compile was stored and was returned
    byte for byte by ``scripts.source``). Only ``error`` being ``None`` says that
    the script started, so ``raise_for_error`` is the check to make.

    ``name`` is the name that was installed. ``error`` holds ``message``, and
    ``line`` and ``hook`` only where the clock sent them: a compile error had a
    ``line`` and no ``hook``, an error of ``setup`` had both (seen on
    ``awtrix-linux``). Its ``message`` can hold the token of the source that the
    clock failed on, so it can be as large as the source (the answer to a source
    of 8 MiB with one long token echoed it) and is not meant for a log that must
    stay free of the script. With scripting
    switched off the clock saves the source and answers ``error: null`` without
    having run it (seen on ``awtrix-linux`` after a restart).
    """
