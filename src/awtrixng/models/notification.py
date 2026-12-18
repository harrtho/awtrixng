"""The notification."""

from typing import Annotated, Self

from pydantic import AfterValidator, model_validator

from awtrixng.models.base import _NULLABLE
from awtrixng.models.payload import (
    _CONTENT_FIELDS,
    Payload,
    _content_names,
    _filled_fields,
)
from awtrixng.models.sound import SoundInput, _holds_station

# The name that stands for the notification that is shown. On awtrix-linux the
# word was case sensitive: a notification named ``Active`` or ``ACTIVE`` was
# dismissed by that name, and one named ``active`` could not be, as the name
# dismissed the notification that was shown.
_ACTIVE = "active"


def _check_notification_name(name: str) -> str:
    """Return the name of a notification, or raise ``ValueError`` if it is unfit.

    A notification is dismissed by its name in a path. An empty name is no
    route, and ``active`` dismisses the notification that is shown, so neither
    can be dismissed by name. A line feed or a carriage return in a name
    could not be dismissed on awtrix-linux in any way: with percent encoding
    the clock answered 404 and kept the notification. A slash, ``.`` and ``..``
    could be addressed there with percent encoding, but are refused to keep
    the path of a request plain. Anything else was found to work there, as the
    clock read percent encoding: a space, a name of spaces only, a name with
    spaces around it (also `` active`` and ``active ``), a tab, a NUL and
    another control character, a percent sign, a question mark, a number sign,
    a backslash, characters other than ASCII and a name of 4096 characters.
    Other line separators, such as U+2028, were not probed.
    """
    if not name:
        raise ValueError("a name must not be empty")
    if name == _ACTIVE:
        raise ValueError(
            f"{_ACTIVE!r} is reserved for the notification that is shown and "
            "cannot be a name"
        )
    if "/" in name:
        raise ValueError("a name must not hold a slash")
    if name in (".", ".."):
        raise ValueError(f"{name!r} cannot be a name")
    if "\n" in name or "\r" in name:
        raise ValueError("a name must not hold a line break")
    return name


class Notification(Payload):
    """A notification: a payload that is shown once and then goes.

    It takes all fields of the payload, and the fields of its own:

    - ``name`` is how the notification is dismissed later. It is refused if it
      is empty, is ``active``, holds a slash or a line break or is ``.`` or
      ``..``. Spaces and other control characters are allowed. Two
      notifications can have the same name. awtrix-linux dismissed one of them
      for each request.
    - ``hold`` keeps the notification until it is dismissed. That was seen on
      awtrix-linux, not on a clock. By the upstream documentation, and not seen
      on either, ``duration_ms`` is ignored then. It is allowed together with
      ``hold``.
    - ``stack`` says whether the notification waits behind the one that is shown
      (true) or takes its place (false). awtrix-linux did so, also when its
      queue was full, but it was not seen on a clock. By the upstream
      documentation, and not seen on either, the notification is shown at once
      if none is shown.
    - ``wakeup`` shows the notification while the display is off. This too is
      by the upstream documentation, and it was not observed.
    - ``sound`` is played with the notification. It is a name, a ``Sound`` or a
      list of one to four of them. ``""`` and ``None`` (sent as ``null``) mean
      no sound. A ``Sound.station`` is refused: awtrix-linux answered it with
      422 on this route. A station in a list is refused for any sound. A sound
      that the clock has no file for is not checked here, and the upstream
      documentation says that nothing is played then.

    There are no ``lifetime_ms`` and ``lifetime_expiry``. The upstream
    documentation says that a notification accepts and ignores them, so the
    fields are left out and passing them is an error.

    The notification does not need to hold anything to be built. What a
    request must hold is checked when it is made.
    """

    name: Annotated[str, AfterValidator(_check_notification_name)] | None = None
    hold: bool | None = None
    stack: bool | None = None
    wakeup: bool | None = None
    sound: Annotated[SoundInput | None, _NULLABLE] = None

    @model_validator(mode="after")
    def _check_sound(self) -> Self:
        if _holds_station(self.sound):
            raise ValueError(
                "a station cannot be the sound of a notification: "
                "awtrix-linux refused it with 422"
            )
        return self


def _check_notification_content(notification: Notification) -> None:
    """Raise ``ValueError`` if the notification holds nothing to show or play.

    The clock took such a notification, also ``{}``, and showed a blank screen
    for it, so a request refuses it. What counts is a value in ``text``,
    ``icon``, ``icons``, ``bar_chart``, ``line_chart``, ``progress``, ``draw``,
    ``background_color``, ``effect``, ``overlay``, ``layout`` or ``sound``. An
    empty text, list, drawing or sound does not, and ``None`` does not, but a
    number does, also 0. A negative ``progress`` does not, as the clock draws
    it as nothing. ``name``, ``hold``, ``stack``, ``wakeup``, ``duration_ms``
    and ``repeat`` do not, as they only say how a notification is handled.
    """
    fields = (*_CONTENT_FIELDS, "sound")
    if not _filled_fields(notification, fields):
        raise ValueError(
            "a notification must hold something to show or play: "
            f"give a value for at least one of {_content_names(fields)}"
        )
