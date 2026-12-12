"""Requests about the scripts of the clock: reading their source."""

from typing import Final

from awtrixng._requests.base import Operation, parse_text, quote_segment
from awtrixng.models.names import check_app_name

_PATH: Final = "/api/v1/apps/script"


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
