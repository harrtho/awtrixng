"""Requests about the scripts of the clock: reading and installing their source."""

from typing import Final

from awtrixng._requests.base import (
    BodyLimit,
    Operation,
    RawContent,
    model_parser,
    parse_text,
    quote_segment,
)
from awtrixng._requests.files import _is_text_for_the_wire
from awtrixng.models.apps import ScriptResult
from awtrixng.models.names import check_app_name

_PATH: Final = "/api/v1/apps/script"
_CONTENT_TYPE: Final = "text/plain; charset=utf-8"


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
