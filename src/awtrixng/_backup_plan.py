"""The plans of a backup and a restore, and the drivers that run them.

A plan is a generator that yields the operations to send, one after the other,
and gets the answer back, or the error that the operation raised. It does no I/O
and holds no client, so the same plan runs on both clients: ``run_plan`` drives it
with the synchronous client and ``run_plan_async`` with the asynchronous one. A
plan decides which errors it takes, such as the ``404`` of a file that is gone;
an error that it does not catch leaves the plan and reaches the caller.
"""

from collections.abc import Collection, Generator
from typing import TYPE_CHECKING, Any, TypeAlias, TypeVar

from awtrixng._requests.base import Operation
from awtrixng.exceptions import (
    AwtrixError,
    ConflictError,
    DeviceBusyError,
    UnavailableError,
)
from awtrixng.models.backup import BACKUP_KINDS
from awtrixng.models.names import check_app_name

if TYPE_CHECKING:
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient

_T = TypeVar("_T")
Plan: TypeAlias = Generator[Operation[Any], Any, _T]


def scripts_unavailable(error: object) -> bool:
    """Tell whether an error says that the clock cannot take scripts at all.

    That is a ``503`` that is no busy clock, and the ``409`` with the code
    ``scriptsOnHost``, which a clock answers if its scripts run on a script host.
    Any other conflict is an error of one script. A backup and a restore use the
    same rule.
    """
    if isinstance(error, DeviceBusyError):
        return False
    if isinstance(error, UnavailableError):
        return True
    return isinstance(error, ConflictError) and error.code == "scriptsOnHost"


def printable(value: object, limit: int = 64) -> str:
    """Return ``value`` as printable ASCII of 1 to ``limit`` characters.

    A character that is not printable ASCII becomes ``"?"``, the text is cut at
    ``limit``, and ``"unknown"`` stands for what is empty or no text. A backup
    holds the platform and the version of the firmware as such text, and a clock
    can send anything, so the text is made fit before a whole backup is read.
    """
    text = value if isinstance(value, str) else ""
    text = "".join(char if " " <= char <= "~" else "?" for char in text)[:limit]
    return text or "unknown"


def is_sendable_text(*texts: object) -> bool:
    """Tell whether every text is a ``str`` without a control character.

    The clock stores a control character and then answers with it in a form that is
    not JSON, so a name or an address that holds one cannot be sent again.
    """
    return all(
        isinstance(text, str) and not any(ord(char) < 0x20 for char in text)
        for text in texts
    )


def is_app_name(name: object) -> bool:
    """Tell whether ``name`` is a name of an app that a request can carry."""
    try:
        check_app_name(name)
    except ValueError:
        return False
    return True


def check_kinds(kinds: Collection[str] | None) -> frozenset[str]:
    """Return the kinds that are asked for, or all of them for ``None``.

    ``ValueError`` is raised for ``kinds`` that is a ``str`` or no collection, is
    empty, or holds a value that is no kind. The message names the argument and
    never the value.
    """
    if kinds is None:
        return frozenset(BACKUP_KINDS)
    if isinstance(kinds, str | bytes) or not isinstance(kinds, Collection):
        raise ValueError(  # noqa: TRY004
            "kinds must be a collection of kinds, or None"
        )
    if not kinds:
        raise ValueError("kinds must not be empty, use None for all kinds")
    if any(not isinstance(kind, str) or kind not in BACKUP_KINDS for kind in kinds):
        raise ValueError("kinds holds a value that is no kind of backup")
    return frozenset(kinds)


def run_plan(client: "AwtrixClient", plan: Plan[_T]) -> _T:
    """Run a plan with a synchronous client and return what it returns."""
    answer: Any = None
    try:
        operation = next(plan)
        while True:
            failure: AwtrixError | None = None
            try:
                answer = client._send(operation)
            except AwtrixError as error:
                failure = error
            operation = plan.send(answer) if failure is None else plan.throw(failure)
    except StopIteration as done:
        result: _T = done.value
        return result
    finally:
        plan.close()


async def run_plan_async(client: "AsyncAwtrixClient", plan: Plan[_T]) -> _T:
    """Run a plan with an asynchronous client and return what it returns."""
    answer: Any = None
    try:
        operation = next(plan)
        while True:
            failure: AwtrixError | None = None
            try:
                answer = await client._send(operation)
            except AwtrixError as error:
                failure = error
            operation = plan.send(answer) if failure is None else plan.throw(failure)
    except StopIteration as done:
        result: _T = done.value
        return result
    finally:
        plan.close()
