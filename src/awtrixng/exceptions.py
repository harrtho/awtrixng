"""Exceptions raised by the library."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Only the annotations need them, so nothing is imported at run time.
    from awtrixng.models.backup import BackupRestoreResult
    from awtrixng.models.restore import RestoreResult


class AwtrixError(Exception):
    """Base class of all errors raised by this library."""


class ConnectionFailed(AwtrixError):
    """The clock could not be reached, or the connection broke."""


class RequestTimeout(AwtrixError):
    """The clock did not answer in time."""


class InvalidResponseError(AwtrixError):
    """The answer of the clock cannot be read or is not valid."""


class ConfirmationRequiredError(AwtrixError):
    """A destructive operation was called without ``confirm=True``."""


class WebUiRoutesDisabledError(AwtrixError):
    """The operation needs a client with ``allow_web_ui_routes=True``."""


class UnsupportedFeatureError(AwtrixError):
    """The platform or the capabilities of the clock lack a feature."""

    def __init__(self, feature: str, platform: str) -> None:
        super().__init__(feature, platform)
        self.feature = feature
        self.platform = platform

    def __str__(self) -> str:
        return f"{self.feature} is not supported on platform {self.platform}"


class DiscoveryError(AwtrixError):
    """The discovery of clocks could not send its request or listen for answers.

    The message names the port and the kind of the cause, never an address. The
    cause is the ``__cause__``.
    """


class ScriptError(AwtrixError):
    """A script on the clock reported an error."""

    def __init__(
        self, message: str, line: int | None = None, hook: str | None = None
    ) -> None:
        super().__init__(message, line, hook)
        self.message = message
        self.line = line
        self.hook = hook

    def __str__(self) -> str:
        details = []
        if self.line is not None:
            details.append(f"line {self.line}")
        if self.hook is not None:
            details.append(f"hook {self.hook}")
        if not details:
            return self.message
        return f"{self.message} ({', '.join(details)})"


class BackupError(AwtrixError):
    """A backup of the library cannot be made, read or written.

    The message names the kind of the problem and never a value or the name of an
    entry or a file.
    """


_BACKUP_FORMAT_MESSAGES = {
    "not_an_archive": "the data is not a readable ZIP archive",
    "damaged_entry": "an entry of the archive cannot be read",
    "too_large": "the archive or an entry of it is larger than the library takes",
    "too_many_entries": "the archive has more entries than the library takes",
    "bad_entry_name": "the archive has an entry with a name that a backup never has",
    "unsupported_entry": "the archive has an entry of a kind that a backup never has",
    "duplicate_entry": "the archive has two entries of one name",
    "encrypted": "the archive is encrypted, which a backup never is",
    "manifest_missing": "the archive has no manifest",
    "manifest_not_first": "the manifest is not the first entry of the archive",
    "wrong_format": "the archive is no backup of this library",
    "unsupported_version": "the backup has a format version that this library lacks",
    "bad_manifest": "the manifest of the backup is not valid",
    "entry_mismatch": "the entries of the archive differ from those of the manifest",
    "bad_content": "an entry of the backup holds data that is not valid",
}


class BackupFormatError(BackupError):
    """The data is no backup of this library, or is damaged or not valid.

    ``reason`` is a short stable code, such as ``"wrong_format"`` for a ZIP file
    that the web UI of a clock made and ``"entry_mismatch"`` for an entry whose
    size or checksum differs from the manifest. The message holds a fixed text
    for the reason and nothing of the data.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason

    def __str__(self) -> str:
        return _BACKUP_FORMAT_MESSAGES.get(self.reason, "the backup is not valid")


class BackupRestoreError(AwtrixError):
    """A restore of a backup did not complete: entries failed, or it was stopped.

    ``result`` is the ``BackupRestoreResult`` of what was done up to the end or to
    the stop. It lists the ``failures`` and says with ``aborted`` whether the
    restore was stopped before its end by a connection that was lost, a request
    that timed out or a login that was refused, in which case ``__cause__`` is
    that error. What was applied stays applied: a restore merges and has no way
    back. The text holds numbers only, and never a name or a value. ``result``
    does carry the names of the failed entries (``BackupFailure.name``), so
    pickling the error, or dumping its ``result``, includes them.
    """

    def __init__(self, result: "BackupRestoreResult") -> None:
        super().__init__(result)
        self.result = result

    def __str__(self) -> str:
        failed = len(self.result.failures)
        text = f"{failed} entries of the backup were not restored"
        if self.result.aborted:
            text = "the restore of the backup was stopped, and " + text
        return text


class ApiError(AwtrixError):
    """The clock answered a request with an error.

    ``code`` is a stable name for the error, while the wording of ``message``
    may change between firmware versions. ``field`` names the key at fault, if
    the clock knows it. All three are ``None`` if the answer does not contain
    them.
    """

    def __init__(
        self,
        status: int,
        code: str | None = None,
        message: str | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(status, code, message, field)
        self.status = status
        self.code = code
        self.message = message
        self.field = field

    def __str__(self) -> str:
        text = f"HTTP {self.status}"
        if self.code is not None:
            text += f" {self.code}"
        if self.message is not None:
            text += f": {self.message}"
        if self.field is not None:
            text += f" (field: {self.field})"
        return text


class BadRequestError(ApiError):
    """The request cannot be processed (status 400)."""


class RestoreRejectedError(BadRequestError):
    """The clock rejected a backup that it was restoring (status 400).

    ``result`` is what the clock answered: ``result.error`` is the reason, and
    ``result.applied`` and ``result.warnings`` tell what was done before the
    backup was rejected. Entries that were applied stay applied, so a rejection
    does not mean that nothing changed. ``message`` is the reason of the clock and
    ``code`` and ``field`` are ``None``. The text of the exception is the same as
    that of any ``ApiError``: the status and the reason. The warnings, which can
    name the entries of the file, are only in ``result``.
    """

    def __init__(self, result: "RestoreResult") -> None:
        super().__init__(400, None, result.error)
        # Calling the class with these arguments again builds the same error,
        # which copying and pickling do.
        self.args = (result,)
        self.result = result


class AuthenticationError(ApiError):
    """The user name or password is missing or wrong (status 401)."""


class ForbiddenError(ApiError):
    """The request is not allowed (status 403)."""


class NotFoundError(ApiError):
    """The route or the named object does not exist (status 404)."""


class ConflictError(ApiError):
    """The request conflicts with the state of the clock (status 409)."""


class PayloadTooLargeError(ApiError):
    """The request body is too large (status 413).

    Also raised before sending if the body is known to be too large.
    """


class InvalidValueError(ApiError):
    """A value in the request is not valid (status 422)."""


class InsufficientStorageError(ApiError):
    """The clock has no room left for what was sent (status 507)."""


class NotPersistedError(InsufficientStorageError):
    """A change is active but not saved, so a reboot loses it (status 507)."""


class UnavailableError(ApiError):
    """The clock cannot do what was asked (status 503)."""


class DeviceBusyError(UnavailableError):
    """The clock is busy for a moment (status 503, code ``serviceBusy``)."""


_FIRMWARE_UPDATE_MESSAGES = {
    "failed": "the clock reported that the firmware update failed",
    "not_confirmed": "the firmware update was not confirmed in time",
}


class FirmwareUpdateError(AwtrixError):
    """A firmware update was uploaded, but it was not confirmed.

    ``reason`` is ``"failed"`` if the clock reported that the update failed and
    ``"not_confirmed"`` if nothing showed within the time that was given that
    the new firmware runs. ``previous_version`` is the version before the upload
    and ``version`` the last one that was seen afterwards, or ``None``. The
    upload may have changed the clock all the same. ``update_error`` is the
    error text that the clock reported, if any, and is left out of ``str`` and
    ``repr``, as the clock can write anything into it. If the last attempt to
    ask the clock failed, that error is the ``__cause__``.
    """

    def __init__(
        self,
        reason: str,
        previous_version: str,
        version: str | None = None,
        update_error: str | None = None,
    ) -> None:
        super().__init__(reason, previous_version, version)
        self.reason = reason
        self.previous_version = previous_version
        self.version = version
        self.update_error = update_error

    def __str__(self) -> str:
        return _FIRMWARE_UPDATE_MESSAGES.get(self.reason, "the firmware update failed")
