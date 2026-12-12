"""Requests about the scripts of the clock: reading, installing and updating them."""

import math
import re
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import (
    BodyLimit,
    Operation,
    RawContent,
    Requirement,
    model_parser,
    parse_ok,
    parse_text,
    quote_segment,
)
from awtrixng._requests.files import _is_text_for_the_wire
from awtrixng.models.apps import ScriptConfig, ScriptResult
from awtrixng.models.colors import Color, Hsv, _color_to_wire
from awtrixng.models.names import check_app_name

_PATH: Final = "/api/v1/apps/script"
_UPDATE_PATH: Final = "/api/v1/apps/script-update"
_APPS_PATH: Final = "/api/v1/apps"
_CONTENT_TYPE: Final = "text/plain; charset=utf-8"
# The key of a setting, as the clock accepts it in the header of a script.
_SETTING_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,23}")
# The clock offers the conditional update with this flag. A route that is behind
# a flag has no fallback: the update is never replaced by an install.
_UPDATES: Final = Requirement(
    "the conditional update of a script", flags=frozenset({"scriptUpdates"})
)


def _script_path(name: str) -> str:
    """Return the path of the script of a name, after the name has been checked."""
    return f"{_PATH}/{quote_segment(check_app_name(name))}"


def get_script_source(name: str) -> Operation[str]:
    """Read the source of the script ``name`` as text.

    The request is a ``GET`` without a body and a query. It asks for the content
    as it is stored with ``Accept-Encoding: identity``. The text is returned
    exactly as the clock sends it: no newline is changed, a byte order mark stays
    and nothing is stripped. An empty source is a valid answer. A source that is
    no valid UTF-8 raises ``InvalidResponseError``, which never holds the
    content.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved
    words. On ``awtrix-linux`` the clock refused the four words and every name
    that did not match with 400 (``BadRequestError``, code ``invalidName``,
    field ``name``). The names are case sensitive there: ``Foo`` and ``foo``
    were two scripts.

    A script that does not exist is answered with 404 (``NotFoundError``,
    ``no such script``), also for ``Time`` and ``Date``, which are no scripts. A
    clock without scripting answers 503 (``UnavailableError``, ``no scripting``,
    upstream documentation; not seen), and one whose scripts run on a script host
    409 (``ConflictError``, code ``scriptsOnHost``, upstream documentation; not
    seen). The route also answers while scripting is
    switched off, so that a script that made the clock unreachable can be read
    (upstream documentation, and seen on ``awtrix-linux`` after a restart with
    scripting off). ``HEAD`` is answered with 405 there, and it is not used.
    """
    return Operation(
        method="GET",
        path=_script_path(name),
        headers={"Accept-Encoding": "identity"},
        parse=parse_text,
    )


def install_script(name: str, source: str) -> Operation[ScriptResult]:
    """Install the script ``name`` with ``source``, or replace the one of that name.

    The request is a ``PUT`` whose body is the UTF-8 encoding of ``source`` and
    nothing else, with the type ``text/plain; charset=utf-8``. The text is not
    changed: no newline is normalised, no byte order mark is added or removed
    and nothing is stripped, and the clock gave back the same bytes (seen on
    ``awtrix-linux`` for ASCII, accents, characters outside the BMP, a byte
    order mark, CRLF, a lone CR, tabs and a NUL). The size is not limited here:
    the clock decides, and ``awtrix-linux`` took a source of 8 MiB (8388608
    bytes) and refused one of 16 MiB with 413 (``PayloadTooLargeError``, ``body
    exceeds 8388608 bytes``). Nothing about the content is checked, and the
    clock refused an empty body with 422 (``InvalidValueError``, field
    ``source``) while a body of whitespace only was stored and answered with an
    ``error``.

    The answer is a ``ScriptResult``. A script that does not compile or fails in
    its ``setup`` is installed all the same, and the answer is 200 with its
    ``error`` set, so ``raise_for_error`` of the result is the check to make. A
    new install replaces the source also if the script before had an error. A
    request that is repeated, also after a timeout, installs the same source
    again, so it is safe to repeat. A request that timed out may have installed
    the script all the same.

    ``name`` is checked as for ``get_script_source``. ``ValueError`` is raised,
    before anything is sent, for a name that is refused, and for a ``source``
    that is no ``str`` or cannot be written as UTF-8, such as one with a lone
    surrogate; the messages never hold the source or the name, except one of the
    four reserved words. A name of a built-in app, such as ``Time``, was refused
    by the clock with 422 (``InvalidValueError``, field ``name``). A clock in
    setup mode answers 403 (``ForbiddenError``, upstream documentation; not
    seen). A clock whose scripts run on a script host answers the script routes
    with 409 (``ConflictError``, code ``scriptsOnHost``, upstream documentation;
    not seen). 507 (``InsufficientStorageError``) means that there is not enough
    memory, and ``NotPersistedError`` is raised for one whose message says ``not
    saved yet``; neither was seen on ``awtrix-linux``. There, with the 8 MiB of
    storage in use, scripts of 3 MiB and of 4 MiB that were installed further
    were answered with 200 and ``error: null`` and were listed as apps, but they
    were missing from the files of ``/SCRIPTS``, and ``get_script_source``
    answered 200 for some of them and 404 for others. A busy clock is retried.
    A 415 was seen for a body that was sent with a ``Content-Encoding`` other
    than ``identity``; this library never sets one.
    """
    path = _script_path(name)
    data = _is_text_for_the_wire(source, "a source").encode()
    return Operation(
        method="PUT",
        path=path,
        content=RawContent(data, _CONTENT_TYPE),
        parse=model_parser(ScriptResult),
        body_limit=BodyLimit.NONE,
    )


def update_script(
    name: str, source: str, *, expected_source: str | None
) -> Operation[None]:
    """Replace the script ``name`` with ``source`` if it is unchanged.

    The request is a ``PUT`` whose body is the JSON object with the keys
    ``expected_source`` and ``source``, in this order, as UTF-8 that is not
    escaped, with the type ``application/json``. ``expected_source`` is always
    sent, also as ``null``: ``None`` asks the clock to create the script only if
    no script of that name exists. Both texts are sent as they are given, and the
    clock compared them byte for byte (seen on ``awtrix-linux`` for CRLF, a lone
    CR, a missing newline at the end, a byte order mark, a tab, a NUL and
    characters outside the BMP); the text of ``get_script_source`` is the one to
    send back. The size is not limited here: the clock decides, and
    ``awtrix-linux`` refused a body of more than 8388608 bytes with 413
    (``PayloadTooLargeError``, ``body exceeds 8388608 bytes``), which counts both
    texts and the JSON around them.

    The answer is ``{"ok": true}`` and the call returns ``None``. Nothing about
    the script is reported: an error that happens while it runs later is not
    part of the answer. A source that is the same as the stored one was answered
    with 200 also if it did not compile, as nothing was replaced.

    A source that has changed, and a script that was to be created but exists, are
    answered with 409 (``ConflictError``, code ``scriptChanged``, message ``script
    changed``) and cannot be told apart. A script that does not exist, for a text
    as ``expected_source``, is answered with 404 (``NotFoundError``). A new
    source that does not compile or fails in its ``setup`` is answered with 422
    (``InvalidValueError``, code ``validationFailed``), and the old script is
    stored and kept; the message ends with ``old version restored``, or with
    ``old version kept, restart`` if the script before was one that did not
    compile, and a script that was to be created is not stored. The 422 holds no
    line and no hook, and a field only for the name of a built-in app, such as
    ``Time``. An empty source is answered with 422 as well, with the message
    ``invalid source or expected_source`` and no field. Malformed JSON is answered
    with 400 (``invalidJson``).
    507 (``InsufficientStorageError``) means that there is not enough room, and a
    clock whose scripts run on a script host answers the script routes with 409
    (``ConflictError``, code ``scriptsOnHost``); both are upstream documentation
    and were not seen on ``awtrix-linux`` for this request.
    A clock whose scripting is switched off answered with 503 (``UnavailableError``,
    ``scripting is off``), after the name was checked. A request that is repeated
    after it was applied is answered with 409, so it is NOT safe to repeat, and a
    request that timed out may have been applied all the same.

    The clock must report the capability ``scriptUpdates``. If it does not,
    ``UnsupportedFeatureError`` is raised before anything is sent, and a 404 is
    read as the same error if the capabilities no longer have the flag. This
    request is never replaced by an install. A busy clock is retried with the
    same bytes.

    ``name`` is checked as for ``get_script_source``. ``ValueError`` is raised,
    before anything is sent, for a name that is refused, and for a ``source`` or
    an ``expected_source`` that is no ``str`` (``expected_source`` may also be
    ``None``) or cannot be written as UTF-8, such as one with a lone surrogate;
    the messages never hold the name or a text, except one of the four reserved
    words. ``expected_source`` is required: leaving it out raises ``TypeError``.
    """
    path = f"{_UPDATE_PATH}/{quote_segment(check_app_name(name))}"
    expected = (
        None
        if expected_source is None
        else _is_text_for_the_wire(expected_source, "an expected source")
    )
    body = {
        "expected_source": expected,
        "source": _is_text_for_the_wire(source, "a source"),
    }
    return Operation(
        method="PUT",
        path=path,
        json_body=body,
        parse=parse_ok,
        requires=_UPDATES,
        body_limit=BodyLimit.NONE,
    )


def _config_path(name: str) -> str:
    """Return the path of the settings of a script, after the name was checked."""
    return f"{_APPS_PATH}/{quote_segment(check_app_name(name))}/config"


def get_script_config(name: str) -> Operation[ScriptConfig]:
    """Read the settings that the script ``name`` offers, with their values.

    The request is a ``GET`` without a body and a query. A script that declares
    no settings is answered with 200 and no fields, and so is one that did not
    compile (seen on ``awtrix-linux``), as the clock reads the header and not the
    program. A script that changed its own settings is listed with the value that
    it stored.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved
    words. The clock refused the same names with 400 (``BadRequestError``, code
    ``invalidName``, field ``name``; seen on ``awtrix-linux``). A script that does
    not exist is answered with 404 (``NotFoundError``, ``no such script``), also
    for ``Time`` and ``Date``, which are no scripts. The settings of a built-in
    app are read with ``get_builtin_config``. A script named ``builtin`` has its
    settings under this route (seen on ``awtrix-linux``).

    A clock without scripting answers 503 (``UnavailableError``, ``no scripting``,
    upstream documentation; not seen), 507 (``InsufficientStorageError``) means
    that there is not enough memory (upstream documentation; not seen) and one
    whose scripts run on a script host answers 409 (``ConflictError``, code
    ``scriptsOnHost``, upstream documentation; not seen). The route answered while
    scripting was switched off (seen on ``awtrix-linux`` after a restart). With
    a login set, the clock answers 401 (``AuthenticationError``, seen). ``HEAD``
    was answered with 405 and is not used. A busy clock is retried.
    """
    return Operation(
        method="GET", path=_config_path(name), parse=model_parser(ScriptConfig)
    )


def _check_setting_key(key: object) -> str:
    """Return the key of a setting, or raise ``ValueError`` without echoing it."""
    if not isinstance(key, str):
        raise ValueError(  # noqa: TRY004
            f"the key of a setting must be a str, not {type(key).__name__}"
        )
    if _SETTING_KEY.fullmatch(key) is None:
        raise ValueError("the key of a setting must match [A-Za-z_][A-Za-z0-9_]{0,23}")
    return key


def _check_setting_value(key: str, value: object) -> object:
    """Return the value of one setting as it is sent, or raise ``ValueError``.

    The message names the key and never shows the value.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        try:
            return _is_text_for_the_wire(value, "a text")
        except ValueError:
            raise ValueError(f"{key}: the text is not valid text") from None
    if isinstance(value, int):
        try:
            # Python refuses to write a number of more than 4300 digits.
            str(value)
        except ValueError:
            raise ValueError(f"{key}: a whole number is too large") from None
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{key}: a float must be finite")
        return value
    if isinstance(value, Color | Hsv):
        return _color_to_wire(value)
    raise ValueError(
        f"{key}: a {type(value).__name__} cannot be sent, only a bool, a str, a "
        "number, a Color or an Hsv"
    )


def update_script_config(
    name: str, changes: Mapping[str, object]
) -> Operation[ScriptResult]:
    """Change settings of the script ``name`` and restart it.

    The request is a ``PATCH`` whose body is the JSON object of the changes, in
    the order of the mapping, as UTF-8 that is not escaped, with the type
    ``application/json``. The body is built here, so a later change of
    ``changes`` is not seen. A ``Color`` is sent as ``"#RRGGBB"`` and an ``Hsv``
    as ``["HSV", h, s, v]``; the clock stored both as the number of the color
    (seen on ``awtrix-linux``, which also took ``"#rrggbb"``, ``"#RGB"`` and
    ``[r, g, b]``). Numbers, texts and ``bool`` are sent as they are, so a
    ``str`` such as ``"#00FF00"`` is read by the clock as a color for a color
    setting.

    **Saving restarts the script**, as sending its source again does: ``init``
    and ``setup`` run again with the new values, and what the script held in
    memory is dropped. On ``awtrix-linux`` a counter in an object of the script
    started again from 1, and the values that the script stored stayed. A
    request that the clock refused with 422
    did not restart it.

    The answer is a ``ScriptResult``. The restarted script can fail, and the
    answer is 200 with its ``error`` set, so ``raise_for_error`` of the result is
    the check to make; on ``awtrix-linux`` an error in ``setup`` came with a
    ``line`` and the ``hook`` ``setup``. All of the changes are applied or none:
    one that the clock refuses is answered with 422 (``InvalidValueError``, code
    ``validationFailed``, field the key, message such as ``who: expected a
    string``, ``mode: not an option`` or ``who: longer than 8 characters``) and
    nothing is written and the script is not restarted (seen). The same 422 comes
    for a key that the script did not declare (``unknown setting``) and for a
    script without settings (``no settings``). A number below the ``min`` of its
    setting or above its ``max`` is not refused: it is set to the nearest limit,
    and a ``slider`` is limited to 0 to 100 if the header gives no limits (seen).
    ``step`` was not applied: 7 and 7.5 were kept for a step of 5. A number
    setting without limits took every number that was tried, up to 1e300, and
    kept about ten significant digits (123456789.123 came back as 123456789.1).
    The clock changed a number for a color setting that is outside 0 to 16777215
    without a sign (-1 and 16777216 became 0, and 4294967295 became 16777215),
    and the type of a setting is not known here, so a number that is meant as a
    color should be sent as a ``Color`` or as ``"#RRGGBB"``. The value that a script stores itself, such
    as one that is not valid for its type, is not checked by the clock.

    ``name`` is checked as for ``get_script_config``. ``ValueError`` is raised,
    before anything is sent, for a ``name`` that is refused and then for
    ``changes`` that are no ``Mapping``, are empty, or hold a key that is no
    ``str`` matching ``[A-Za-z_][A-Za-z0-9_]{0,23}`` or a value that is not a
    ``bool``, a ``str`` that can be written as UTF-8, a whole number of at most
    4300 digits, a finite ``float``, a ``Color`` or an ``Hsv``. ``None``, lists,
    mappings and ``bytes`` are refused. Nothing is checked against the
    settings of the script: which keys and types it has is for the clock to say.
    The messages name the key, and never the value or a refused key. An empty
    mapping is refused because the clock restarted the script for it and changed
    nothing (seen).

    A script that does not exist is answered with 404 (``NotFoundError``), also
    for ``Time`` and ``Date``. A body that is no JSON is answered with 400
    (``invalidJson``), and one that is no object with 422; both cannot be sent
    from here. A clock whose scripting is switched off answered 503
    (``UnavailableError``, ``scripting is off``, seen), and one in setup mode 403
    (``ForbiddenError``, upstream documentation; not seen). 507
    (``InsufficientStorageError``, upstream documentation; not seen) means that
    there is not enough memory, and 409 with the code ``scriptsOnHost`` (upstream
    documentation; not seen) that the scripts run on a script host. A busy clock
    is retried with the same bytes. A request that times out is not sent again,
    and it may have been applied all the same; sending it again restarts the
    script once more and changes nothing else.
    """
    path = _config_path(name)
    if not isinstance(changes, Mapping):
        raise ValueError(  # noqa: TRY004
            f"changes must be a mapping, not {type(changes).__name__}"
        )
    if not changes:
        raise ValueError(
            "changes must hold at least one setting: the clock restarts the "
            "script even if nothing is changed"
        )
    body = {
        _check_setting_key(key): _check_setting_value(key, value)
        for key, value in changes.items()
    }
    return Operation(
        method="PATCH", path=path, json_body=body, parse=model_parser(ScriptResult)
    )
