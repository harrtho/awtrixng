"""Names of apps, scripts, melodies and MP3 files.

Names become parts of request paths, so they are checked before sending.
"""

import re
from typing import Annotated, TypeAlias

from pydantic import AfterValidator, Strict

_APP_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")
_MELODY_NAME = re.compile(r"[A-Za-z0-9_-]{1,24}")
_MP3_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")
# These are routes below the app routes.
_RESERVED_APP_NAMES = frozenset({"active", "next", "previous", "order"})


def _match(pattern: re.Pattern[str], name: str) -> str:
    if pattern.fullmatch(name) is None:
        raise ValueError(f"a name must match {pattern.pattern}")
    return name


def _check_app_name(name: str) -> str:
    if name in _RESERVED_APP_NAMES:
        raise ValueError(f"the name {name!r} is reserved")
    return _match(_APP_NAME, name)


def check_app_name(name: object) -> str:
    """Return the name of an app or a script, after it has been checked.

    ``ValueError`` is raised for a name that is no ``str``, is reserved or does
    not match the rule of the clock. The message of a name that is no ``str`` or
    does not match holds neither the name nor its content. The message of a
    reserved name holds that name, which is one of the four reserved words.
    """
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    return _check_app_name(name)


def _check_melody_name(name: str) -> str:
    return _match(_MELODY_NAME, name)


def _check_mp3_name(name: str) -> str:
    return _match(_MP3_NAME, name)


# The name of an app or a script.
AppName: TypeAlias = Annotated[str, Strict(), AfterValidator(_check_app_name)]
# The name of a melody.
MelodyName: TypeAlias = Annotated[str, Strict(), AfterValidator(_check_melody_name)]
# The name of an MP3 file, without ".mp3".
Mp3Name: TypeAlias = Annotated[str, Strict(), AfterValidator(_check_mp3_name)]
