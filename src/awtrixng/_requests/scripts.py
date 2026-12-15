"""Requests about the scripts of the clock: reading, installing and updating them."""

import math
import re
from collections.abc import Mapping
from typing import Final

from pydantic import JsonValue, TypeAdapter

from awtrixng._requests.audio import check_mp3_name
from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    RawContent,
    Requirement,
    list_parser,
    model_parser,
    parse_ok,
    parse_text,
    quote_segment,
)
from awtrixng._requests.files import _is_text_for_the_wire
from awtrixng.models.apps import ScriptConfig, ScriptResult, SharedValue
from awtrixng.models.audio import ScriptSoundList
from awtrixng.models.colors import Color, Hsv, _color_to_wire
from awtrixng.models.names import check_app_name

_PATH: Final = "/api/v1/apps/script"
_UPDATE_PATH: Final = "/api/v1/apps/script-update"
_APPS_PATH: Final = "/api/v1/apps"
_SHARED_PATH: Final = "/api/v1/scripts/shared"
_CONTENT_TYPE: Final = "text/plain; charset=utf-8"
_SOUND_FIELD: Final = "file"
_SOUND_CONTENT_TYPE: Final = "audio/mpeg"
# The key of a setting, as the clock accepts it in the header of a script.
_SETTING_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,23}")
# How many lists and objects may be nested in one value of the data of a script. The
# clock read a list in 15 levels and an object in 14 (seen on awtrix-linux) and
# refused deeper ones as JSON that is not valid, so the limit is the lower one.
_MAX_DATA_DEPTH: Final = 14
# The range of a whole number that the clock keeps, and the largest float that fits
# in 32 bits, which the clock uses for a float (seen on awtrix-linux).
_INT64_MIN: Final = -(2**63)
_INT64_MAX: Final = 2**63 - 1
_MAX_FLOAT: Final = 3.4028234663852886e38
# How many values, with those inside lists and mappings, one call may hold. A body
# of the size that the clock takes (8 MiB) holds fewer than this many numbers.
_MAX_DATA_NODES: Final = 5_000_000
# How much of a key is shown in a message.
_SHOWN_KEY: Final = 40
_DATA_ADAPTER: Final = TypeAdapter(dict[str, JsonValue])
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


def _data_path(name: str) -> str:
    """Return the path of the data of a script, after the name was checked."""
    return f"{_APPS_PATH}/{quote_segment(check_app_name(name))}/data"


def _parse_data(
    status: int, headers: Mapping[str, str], content: bytes
) -> dict[str, JsonValue]:
    """Return the data of a script, which is one JSON object."""
    return _DATA_ADAPTER.validate_json(content)


def get_script_data(name: str) -> Operation[dict[str, JsonValue]]:
    """Read what the script ``name`` stored with ``store.set``, as a ``dict``.

    The request is a ``GET`` without a body and a query. The answer is one JSON
    object, and anything else raises ``InvalidResponseError``. A script that
    stored nothing and one that did not compile are answered with ``{}`` and 200
    (seen on ``awtrix-linux``). The settings of the script are not in it, and a
    key that the script cleared with ``store.set(key, nil)`` is gone (seen). The
    order of the keys is not the order of writing. A script that is named
    ``builtin`` or ``data`` has its data under this route like any other
    (seen).

    The values keep their JSON types, with these limits of the clock (seen on
    ``awtrix-linux``): a float is written with six digits, so 123456789.125
    came back as ``1.23457e+08``, a float with no fraction such as 2.0 came back
    as the whole number 2, and -0.0 as ``-0`` and after a restart of the script
    as 0.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved
    words. The clock refused the same names with 400 (``BadRequestError``, code
    ``invalidName``, field ``name``; seen). A script that does not exist is
    answered with 404 (``NotFoundError``, ``no such script``), also for ``Time``
    and ``Date``, which are no scripts (seen). The data answered while scripting
    was switched off (seen after a restart on ``awtrix-linux``); a clock
    without scripting answers 503 (``UnavailableError``, upstream documentation;
    not seen), and one that answers 507 (``InsufficientStorageError``) has not
    enough memory (upstream documentation; not seen). With a login set, the
    clock answers 401 (``AuthenticationError``, seen). ``HEAD`` was answered
    with 405 and is not used. A busy clock is retried.
    """
    return Operation(method="GET", path=_data_path(name), parse=_parse_data)


def _shown(key: str) -> str:
    """Return a key as it is named in a message: escaped and cut short."""
    text = repr(key)
    return text if len(text) <= _SHOWN_KEY else text[: _SHOWN_KEY - 1] + "…"


def _check_data_key(key: object, where: str) -> str:
    """Return a key of the data, or raise ``ValueError`` without echoing it."""
    if not isinstance(key, str):
        raise ValueError(  # noqa: TRY004
            f"{where} must be a str, not {type(key).__name__}"
        )
    try:
        key.encode()
    except UnicodeEncodeError:
        raise ValueError(f"{where} is not valid text") from None
    if "\x00" in key:
        raise ValueError(f"{where} must not hold a NUL")
    return key


def _check_data_value(
    key: str, value: object, budget: list[int], depth: int = 0
) -> object:
    """Return a copy of one value of the data as it is sent, or raise ``ValueError``.

    ``depth`` is the number of lists and objects around the value. ``budget``
    holds the number of values that may still be looked at, for the whole of the
    changes: a list that holds the same list many times is no deeper than the
    limit but is as large as all its copies. The message names the top key and
    never shows the value.
    """
    shown = _shown(key)
    budget[0] -= 1
    if budget[0] < 0:
        raise ValueError(
            f"{shown}: more than {_MAX_DATA_NODES} values in the changes, "
            "or a value that holds the same value many times"
        )
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        try:
            text = _is_text_for_the_wire(value, "a text")
        except ValueError:
            raise ValueError(f"{shown}: the text is not valid text") from None
        if "\x00" in text:
            # The clock dropped all the data of the script for a NUL.
            raise ValueError(f"{shown}: a text must not hold a NUL")
        return text
    if isinstance(value, int):
        # The clock wrapped a number outside of 64 bits around.
        if not _INT64_MIN <= value <= _INT64_MAX:
            raise ValueError(f"{shown}: a whole number must fit in 64 bits")
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{shown}: a float must be finite")
        if abs(value) > _MAX_FLOAT:
            # The clock dropped the key, and deleted one that was there.
            raise ValueError(f"{shown}: a float is too large for the clock")
        return value
    if isinstance(value, list | Mapping):
        if depth >= _MAX_DATA_DEPTH:
            raise ValueError(
                f"{shown}: nested deeper than {_MAX_DATA_DEPTH} levels, "
                "or it holds itself"
            )
        if isinstance(value, list):
            return [_check_data_value(key, item, budget, depth + 1) for item in value]
        return {
            _check_data_key(item_key, f"{shown}: a key inside the value"): (
                _check_data_value(key, item, budget, depth + 1)
            )
            for item_key, item in value.items()
        }
    raise ValueError(
        f"{shown}: a {type(value).__name__} cannot be sent, only None, a bool, a "
        "str, a number, and lists and mappings of these"
    )


def update_script_data(
    name: str, changes: Mapping[str, object]
) -> Operation[ScriptResult]:
    """Change what the script ``name`` stored, and restart it.

    The request is a ``PATCH`` whose body is the JSON object of the changes, in
    the order of the mapping, as UTF-8 that is not escaped (seen on
    ``awtrix-linux``: a character outside of the first plane was stored
    correctly only as UTF-8, not as the escape of its two halves), with the type
    ``application/json``. The body is built here, so a later change of
    ``changes`` is not seen. A key is set to its value, replacing what was there
    or adding it, and a key whose value is ``None`` is removed (seen). A key
    that is not given is kept. A key that is declared as a setting of the script
    is refused by the clock with 422 and nothing is written; the settings are
    changed by ``get_script_config`` and ``update_script_config``.

    **Saving restarts the script**, as sending its source again does: ``init``
    and ``setup`` run again and see the new values, and what the script held in
    memory is dropped (seen: a counter that the script keeps in ``store`` went
    up by one for each request, also for the empty object). A request that the
    clock refused with 422 did not restart it. Whatever the script had shared is
    dropped with the restart and shared again by the script, if it does (seen).

    The answer is a ``ScriptResult``. The restarted script can fail, and the
    answer is 200 with its ``error`` set, and the new values are saved all the
    same (seen). ``raise_for_error`` of the result is the check to make.

    A value of ``changes`` is ``None`` (to remove the key), a ``bool``, a
    ``str`` that can be written as UTF-8 and holds no NUL, a whole number from
    -2**63 to 2**63 - 1, a finite ``float`` of at most 3.4028234663852886e38, or
    a ``list`` or a mapping of these, nested at most 14 levels. A nested value
    is stored as it is: a nested mapping replaces what was stored for the key,
    and a ``None`` in it stays a null (seen). ``ValueError`` is raised for
    ``Color``, ``Hsv``, ``nan``, infinities, ``bytes``, sets, tuples and every
    other type, and for a nested key that is no ``str``.

    The clock does not check the types, and changed some values silently (seen
    on ``awtrix-linux``). What destroys data is refused here: a text with a NUL,
    in a value or a key, made the clock drop all the data of the script and
    answer 200; a whole number beyond 64 bits was wrapped around into another
    number; a float beyond 32 bits was not stored, and removed the key if it
    was stored (3.4028235e38 was kept, 3.45e38 was not). The depth of 14 comes
    from ``awtrix-linux``, which refused 15 levels of mappings and 16 of lists
    as invalid JSON; it was not checked on an ESP32. The clock keeps about 6
    significant digits of a float (123456789.125 came back as 1.23457e+08),
    stored 1e-300 as 0, wrote 2.0 as 2 and read -0.0 back as -0; this is not
    checked here.

    ``name`` is checked as for ``get_script_data``. ``ValueError`` is raised,
    before anything is sent, for a ``name`` that is refused and then for
    ``changes`` that are no ``Mapping``, are empty, hold a key that is no
    ``str``, is empty, holds a NUL or cannot be written as UTF-8, or hold a
    value that is refused, or more than 5 million values. The messages name the
    key in escaped and shortened form, and never the value. An empty mapping is
    refused because the clock restarted the script for it and changed nothing
    (seen). Any other key was taken (seen: 1024 characters, spaces, dots, which
    do not nest, and a key that the script writes itself).

    A body above the limit of the platform raises ``PayloadTooLargeError``
    before it is sent: 8192 bytes for ``esp32`` and ``esp32s3``, 2 MiB for every
    platform but ``linux``.
    ``awtrix-linux`` took a body of 8388608 bytes and answered 413 for one of
    8388609; that is no limit of a clock.

    A script that does not exist is answered with 404 (``NotFoundError``), also
    for ``Time`` and ``Date``. A body that is no JSON is answered with 400
    (``invalidJson``), and one that is no object, is empty or has a key of a
    setting with 422 (``InvalidValueError``, code ``validationFailed``; the
    ``field`` is the key for a setting), as seen. A body with another type than
    ``application/json`` is answered with 415; it cannot be sent from here. A
    clock whose scripting is switched off answered 503 (``UnavailableError``,
    ``scripting is off``, seen) and one in setup mode answers 403
    (``ForbiddenError``, upstream documentation; not seen). 409
    (``ConflictError``, ``scriptsOnHost``) is upstream documentation as well, and
    507 (``InsufficientStorageError``, nothing changed). Memory ran out without
    an error on ``awtrix-linux``: it kept 7 MiB of the values of a script and
    left out what was written beyond that, with 200. A busy clock is retried with
    the same bytes. A request that times out is not sent again, and it may have
    been applied all the same.
    """
    path = _data_path(name)
    if not isinstance(changes, Mapping):
        raise ValueError(  # noqa: TRY004
            f"changes must be a mapping, not {type(changes).__name__}"
        )
    if not changes:
        raise ValueError(
            "changes must hold at least one key: the clock restarts the script "
            "even if nothing is changed"
        )
    body = {}
    budget = [_MAX_DATA_NODES]
    for key, value in changes.items():
        _check_data_key(key, "a key")
        if not key:
            raise ValueError("a key must not be empty")
        body[key] = _check_data_value(key, value, budget)
    return Operation(
        method="PATCH", path=path, json_body=body, parse=model_parser(ScriptResult)
    )


def get_shared_values() -> Operation[list[SharedValue]]:
    """Read the values that scripts share with each other, as a list.

    The request is a ``GET`` without a body and a query. The list is grouped by
    the owner and sorted by key, and empty if nothing is shared (seen on
    ``awtrix-linux``: owners in the order of their bytes, so an owner with a
    capital letter came before every owner in small letters, and keys in the
    same order). It
    only reads: ``POST``, ``PUT``, ``PATCH`` and ``DELETE`` were answered with
    405 (``allowed: GET``) and the route does not take a trailing slash. An
    answer that is no list raises ``InvalidResponseError``.

    A value is shared by one script and can be changed only by it. Only keys of
    1 to 24 letters, digits, underscores and hyphens, and single values (a
    number, a bool or a text) are shared, and the script is told by the
    ``False`` of ``shared.set`` when a write is refused (seen: dots, spaces and
    an empty or a longer key, lists and mappings). A ``real`` that is not finite
    has the value ``None``, and so has one beyond what fits in 32 bits, which
    the clock took for an infinity (seen).

    What a script shares is empty after a restart of the clock, and is dropped
    when the script is removed, saved again or restarted, which includes a
    change of its settings and of its data, and then shared again if the script
    does that (seen). A clock without scripting answers 503
    (``UnavailableError``, ``no scripting``) (seen on ``awtrix-linux`` while
    scripting was switched off). With a login set, the clock answers 401
    (``AuthenticationError``, seen). A busy clock is retried.
    """
    return Operation(method="GET", path=_SHARED_PATH, parse=list_parser(SharedValue))


def check_sound(sound: str) -> str:
    """Return the name of a sound without ``.mp3``, after it has been checked.

    ``ValueError`` is raised as for the name of an MP3 file, but its message
    speaks of a sound, and never holds the value.
    """
    try:
        return check_mp3_name(sound)
    except ValueError as error:
        raise reword_sound_error(error) from None


def reword_sound_error(error: ValueError) -> ValueError:
    """Return the error with "a sound" for "a name" in its message.

    The checks of the name of an MP3 file are shared with the sounds of a script,
    whose argument is called ``sound``. The message holds no value, so the new
    one holds none either.
    """
    text = str(error).replace("a name", "a sound").replace("name must", "sound must")
    return ValueError(text)


def _sounds_path(name: str) -> str:
    """Return the path of the sounds of a script, after the name was checked."""
    return f"{_script_path(name)}/sounds"


def list_script_sounds(name: str) -> Operation[ScriptSoundList]:
    """Read the sounds in the folder of the script ``name``, with their hashes.

    The request is a ``GET`` without a body and a query. The answer must hold a
    list of files, otherwise ``InvalidResponseError`` is raised. A script without
    sounds is answered with an empty list. Nothing is played.

    ``name`` must follow the rule of the name of an app: 1 to 32 letters, digits,
    underscores or hyphens, and none of ``active``, ``next``, ``previous`` and
    ``order``. ``ValueError`` is raised for any other name, before anything is
    sent; the message never holds the name, except one of the four reserved
    words. ``awtrix-linux`` refused the same names with 400 (``BadRequestError``,
    code ``invalidName``, field ``name``) and told ``Foo`` and ``foo`` apart.

    The sounds were listed for an installed script, and also for one that was
    deleted and left its sounds behind (``DELETE /api/v1/apps/{name}`` keeps
    them). 404 (``NotFoundError``, ``no such script``) was the answer when the
    clock had neither the script nor a sound of it, also for ``Time`` and
    ``Date``. With a login set, the clock answers 401 (``AuthenticationError``). ``HEAD`` was answered
    with 405 and is not used. A busy clock is retried.
    """
    return Operation(
        method="GET", path=_sounds_path(name), parse=model_parser(ScriptSoundList)
    )


def upload_script_sound(
    name: str, data: bytes | bytearray | memoryview, sound: str
) -> Operation[None]:
    """Upload ``data`` as the sound ``sound`` of the script ``name``.

    ``sound`` is without ``.mp3``. The body is multipart, with one file in the
    field ``file`` that is called ``<sound>.mp3`` and has the type ``audio/mpeg``.
    It is built in memory: while it is sent, ``bytes`` are held twice and
    ``bytearray`` and ``memoryview`` data three times, as they are copied first.
    The size is not limited here and nothing about the content is checked.

    ``ValueError`` is raised, before anything is sent, for a ``name`` that
    follows no rule of the name of an app (see ``list_script_sounds``), for a
    ``sound`` that is no text, ends with ``.mp3`` or does not match
    ``[A-Za-z0-9_-]{1,32}``, and for ``data`` that is no ``bytes``,
    ``bytearray`` or ``memoryview``. The checks are made in this order, and the
    messages never hold the values.

    A sound of that name is replaced (seen on ``awtrix-linux``: the size and the
    hash changed). The script must be installed: 404 (``NotFoundError``, ``no
    such script``) was the answer for a script that was deleted and still had
    sounds. The clock decides about the content: it took data that starts with
    ``ID3`` and data that starts with ``FF`` and a second byte of ``E0``, ``F3``,
    ``FA``, ``FB`` or ``FF``. It refused empty data, a single byte, ``FF 00``,
    ``FE FB``, text, a WAV header and Ogg data with 415 (``ApiError``, ``expected
    MP3``) and stored nothing then. Only the first bytes were checked. A body
    above 8 MiB (8388608 bytes, the whole body) was refused with 413
    (``PayloadTooLargeError``), and a sound that did not fit in the storage with
    507 (``InsufficientStorageError``, ``write failed``), which kept the sound
    that was there before. A busy clock is retried with the same bytes. The
    longer upload timeout applies, and a request that times out is never
    retried.
    """
    path = _sounds_path(name)
    checked = check_sound(sound)
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    return Operation(
        method="POST",
        path=path,
        files=(
            FilePart(_SOUND_FIELD, f"{checked}.mp3", bytes(data), _SOUND_CONTENT_TYPE),
        ),
        parse=parse_ok,
        body_limit=BodyLimit.NONE,
    )


def delete_script_sound(name: str, sound: str) -> Operation[None]:
    """Delete the sound ``sound`` of the script ``name``, given without ``.mp3``.

    ``ValueError`` is raised, before anything is sent, for a ``name`` that
    follows no rule of the name of an app (see ``list_script_sounds``) and for a
    ``sound`` that is no text, ends with ``.mp3`` or does not match
    ``[A-Za-z0-9_-]{1,32}``; the messages never hold the values.

    The script need not be installed: the sounds that a deleted script left
    behind are deleted the same way (seen on ``awtrix-linux``). A sound that is
    not there is answered with 404 (``NotFoundError``, ``no such MP3``), also for
    a script that is not there and for the second delete of the same sound, so
    the call is not idempotent. The folder of the script goes with its last
    sound.
    """
    path = _sounds_path(name)
    return Operation(
        method="DELETE",
        path=f"{path}/{quote_segment(check_sound(sound))}",
        parse=parse_ok,
    )


def delete_script_sounds(name: str) -> Operation[None]:
    """Delete all the sounds of the script ``name``, and the folder of them.

    ``ValueError`` is raised, before anything is sent, for a ``name`` that
    follows no rule of the name of an app (see ``list_script_sounds``); the
    message never holds the name.

    The script itself stays. The answer was 200 when there was nothing to delete
    and for a script that is not installed, also for ``Time`` and for the second
    call, so the call is idempotent (seen on ``awtrix-linux``). A name in
    another case is another script there. With a folder that could not be
    written, the clock answered 200 and left the sounds in place.
    """
    return Operation(method="DELETE", path=_sounds_path(name), parse=parse_ok)
