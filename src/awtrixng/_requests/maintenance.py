"""Requests that maintain the clock."""

from collections.abc import Mapping
from contextlib import suppress
from typing import Final

from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    parse_ok,
    require_confirmation,
)
from awtrixng.exceptions import AwtrixError, RestoreRejectedError
from awtrixng.models.restore import RestoreResult

_FACTORY_RESET_PATH: Final = "/api/v1/device/factory-reset"
_RESTORE_PATH: Final = "/api/v1/restore"
_RESTORE_FIELD: Final = "file"
# The clock decides by the content, and takes any type.
_RESTORE_CONTENT_TYPE: Final = "application/zip"
_RESTORE_ACTION: Final = "Restoring a backup"
_REJECTED: Final = 400


def factory_reset_device(*, confirm: bool = False) -> Operation[None]:
    """Reset the clock to its factory state, which cannot be undone.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True``
    itself. The request has no body and no query. The clock answers before it
    erases and restarts, so the cached capabilities are dropped once the request
    has been sent, whether it succeeds or not.
    """
    require_confirmation(confirm, "Resetting the clock to its factory settings")
    return Operation(
        method="POST",
        path=_FACTORY_RESET_PATH,
        parse=parse_ok,
        drops_capabilities=True,
    )


def require_restore_confirmation(confirm: object) -> None:
    """Raise ``ConfirmationRequiredError`` unless ``confirm`` is ``True`` itself.

    This is what ``restore_backup`` checks first. It is a function of its own so
    that a caller can ask the question before it reads a file.
    """
    require_confirmation(confirm, _RESTORE_ACTION)


def check_backup_name(filename: str) -> str:
    """Return the name that a backup is sent under, after it has been checked.

    ``ValueError`` is raised for a name that is no text, is empty, holds a
    control character, a quote or a backslash, or cannot be written as UTF-8. The
    message never holds the name.
    """
    if not isinstance(filename, str):
        raise ValueError(  # noqa: TRY004
            f"filename must be a str, not {type(filename).__name__}"
        )
    # The name is checked as it is sent, without a copy of the data.
    encode_multipart([FilePart(_RESTORE_FIELD, filename, b"", _RESTORE_CONTENT_TYPE)])
    return filename


def _parse_restored(
    status: int, headers: Mapping[str, str], content: bytes
) -> RestoreResult:
    """Read the answer to a restore, which must say that it succeeded."""
    result = RestoreResult.model_validate_json(content)
    if not result.ok:
        raise ValueError("expected an answer in which ok is true")
    return result


def _reject_restore(
    status: int, headers: Mapping[str, str], content: bytes
) -> AwtrixError | None:
    """Return ``RestoreRejectedError`` for the answer of a rejected backup.

    That is a 400 whose body is an object in which ``ok`` is ``False`` and
    ``error`` is a text, and that holds a valid result. Any other answer is left
    to the usual mapping of errors, so that a 400 that is no rejection stays a
    ``BadRequestError``.
    """
    if status != _REJECTED:
        return None
    # An answer that is no valid result is no rejection. The error of pydantic
    # can hold the answer, so it is not kept.
    with suppress(ValueError):
        result = RestoreResult.model_validate_json(content)
        if result.ok is False and result.error is not None:
            return RestoreRejectedError(result)
    return None


def restore_backup(
    data: bytes | bytearray | memoryview, filename: str, *, confirm: bool = False
) -> Operation[RestoreResult]:
    """Restore the backup ``data``, a ZIP file, which overwrites what it holds.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True``
    itself. The body is multipart with one file in the field ``file`` that is
    called ``filename`` and has the type ``application/zip``. The request has no
    query. The body is built in memory: while it is sent, ``bytes`` are held
    twice and ``bytearray`` and ``memoryview`` data three times. The size is not
    limited here: the clock refuses a body that is too large with 413.

    The answer is a ``RestoreResult``. A 400 whose body says that the backup was
    rejected is raised as ``RestoreRejectedError``, which holds the result. A
    restore changes the clock, and may have changed it before it was rejected, so
    the cached capabilities are dropped once the request has been sent, whether it
    succeeds or not.

    ``ValueError`` is raised for ``data`` that is no ``bytes``, ``bytearray`` or
    ``memoryview``, and for a ``filename`` that is no text or cannot be sent as the
    name of a file. The messages never hold the values. Nothing about the content
    is checked here.
    """
    require_restore_confirmation(confirm)
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    check_backup_name(filename)
    return Operation(
        method="POST",
        path=_RESTORE_PATH,
        files=(FilePart(_RESTORE_FIELD, filename, bytes(data), _RESTORE_CONTENT_TYPE),),
        parse=_parse_restored,
        body_limit=BodyLimit.NONE,
        map_error=_reject_restore,
        drops_capabilities=True,
    )
