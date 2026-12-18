"""The app that is pushed to the clock."""

from typing import Annotated, Final, Literal, TypeAlias

from pydantic import AfterValidator

from awtrixng.models.payload import (
    _CONTENT_FIELDS,
    Payload,
    _content_names,
    _filled_fields,
)
from awtrixng.models.types import DurationValue

# What happens to a pushed app when its lifetime is over.
LifetimeExpiry: TypeAlias = Literal["remove", "mark"]


def _check_lifetime(milliseconds: int) -> int:
    if milliseconds < 0:
        raise ValueError("a lifetime must not be negative")
    return milliseconds


# How long a pushed app lasts. On awtrix-linux, a negative lifetime and 0 kept
# the app for good, without an error. A text, a bool, ``null`` and a list were
# ignored, and the app stayed. A fraction was cut to a whole number: 1.5 acted
# as 1, and the app vanished at once. A lifetime beyond 32 bits did not wrap
# around: 4294969296 kept the app for good, where a wrap would have removed it
# after 2 seconds. Up to 9223372036854775807 (2**63-1) nothing made the app
# vanish early, and 9223372036854775808 and 18446744073709551621 were ignored,
# so the app stayed. A negative number, a float, a text, a bool and ``None`` are
# refused here, as the clock answers none of them with an error. No upper limit
# is set here. The ESP32 and TC002 builds of the upstream firmware keep the
# lifetime in 32 bits, by their source, where a larger one is cut to 32 bits and
# can turn negative or small. So the request builders refuse a lifetime above
# 2147483647 for the platforms esp32, esp32s3 and tc002, see LONG_DURATIONS. The
# model cannot know the platform.
_Lifetime: TypeAlias = Annotated[DurationValue, AfterValidator(_check_lifetime)]

# The fields that make a pushed app show something. Today these are those of the
# payload. A field that the pushed app alone shows would be added here.
_PUSHED_APP_CONTENT: Final = _CONTENT_FIELDS


class PushedApp(Payload):
    """An app that is pushed to the clock, and stays until it is deleted.

    It takes all fields of the payload, and two of its own:

    - ``lifetime_ms`` is how long the app lasts, in milliseconds or as a
      ``timedelta`` of whole milliseconds, counted from the push. Pushing the
      app again starts the count anew, and a push without a lifetime keeps the
      app for good. 0 and a missing field (the default) mean no limit. An
      explicit ``None`` is refused, as are a negative number, a ``float``, a
      ``str`` and a ``bool``, although awtrix-linux took a negative number as
      no limit. The model sets no upper limit: nothing wrapped around on
      awtrix-linux, and 9223372036854775808 was ignored there, so the app
      stayed. The ESP32 and TC002 builds of the upstream firmware keep the
      lifetime in 32 bits, by their source: a larger one is cut to 32 bits, so
      it can turn negative (the app is kept for good) or small (it ends
      early). This was not tried on a clock. So a lifetime above 2147483647 is
      refused with ``UnsupportedFeatureError`` for a clock of the platform
      ``esp32``, ``esp32s3`` or ``tc002``, after the platform has been read,
      and the app is not sent. A clock of the platform ``linux``, and one
      whose platform is not known, gets it; a ``linux`` clock on a 32-bit host
      is not protected. The same holds for ``duration_ms``, except that a
      duration that turns negative there makes the usual duration apply.
    - ``lifetime_expiry`` says what happens when the lifetime is over:
      ``"remove"`` deletes the app and ``"mark"`` keeps it. The clock used
      ``"remove"`` when it was left out. Other words, also another case, were
      answered with 422 by awtrix-linux. It is allowed without a lifetime, where
      it did nothing that was seen. On awtrix-linux, a kept app was shown with
      a frame of the color ``#6E0700`` around it, 2 pixels thick on the
      52 by 16 pixels of the screen, which is one logical pixel, and it was
      still in the list of apps. The upstream description speaks of a thin
      dark-red frame. None was seen on a clock.

    The fields of a notification that are not listed here, such as ``name``,
    ``hold``, ``stack``, ``wakeup`` and ``sound``, do not exist on a pushed
    app, and passing them is an error. awtrix-linux answered them with 422.

    The app does not need to hold anything to be built. What a request must
    hold is checked when it is made.
    """

    lifetime_ms: _Lifetime | None = None
    lifetime_expiry: LifetimeExpiry | None = None


def _check_pushed_app_content(app: PushedApp) -> None:
    """Raise ``ValueError`` if the app holds nothing to show.

    The clock took an app with only a duration or a lifetime, and one with an
    empty text, list, drawing or icon, and made a blank app of it. Only an empty
    body or ``{}`` was answered with 422. A request refuses all of them. What
    counts is a value in ``text``, ``icon``, ``icons``, ``bar_chart``,
    ``line_chart``, ``progress``, ``draw``, ``background_color``, ``effect``,
    ``overlay`` or ``layout``. An empty text, list or drawing does not, and
    ``None`` does not, but a number does, also 0. A negative ``progress`` does
    not, as the clock draws it as nothing. ``duration_ms``, ``repeat``,
    ``lifetime_ms`` and ``lifetime_expiry`` do not, as they only say how an app
    is handled.
    """
    if not _filled_fields(app, _PUSHED_APP_CONTENT):
        raise ValueError(
            "a pushed app must hold something to show: "
            f"give a value for at least one of {_content_names(_PUSHED_APP_CONTENT)}"
        )
