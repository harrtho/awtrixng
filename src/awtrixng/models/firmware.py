"""The result of installing a firmware."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FirmwareUpdateResult:
    """What ``maintenance.update_firmware`` found out after the upload.

    ``previous_version`` is the version that the clock reported before the
    upload and ``version`` the one that it reported when the update was
    confirmed. They are equal when the same version was installed again, which
    is then shown by an uptime that went down. This is no answer of the clock,
    so it is not a ``ResponseModel``.

    Nothing here was seen on a hardware clock.
    """

    previous_version: str
    version: str
