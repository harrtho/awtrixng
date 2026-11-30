"""Exceptions raised by the library."""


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
