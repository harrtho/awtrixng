"""Decides whether a clock may be used by the hardware tests.

The decision uses what the clock reports about itself, so that the tests never
run against a model that they do not expect. A reason that is returned tells
only the platform or the version that the clock reported, never its address.
"""

import re
from typing import Final

from awtrixng import AwtrixClient
from awtrixng.exceptions import AwtrixError
from tests.hardware.config import DeviceSpec

# The first firmware release that the tests were written for.
MINIMUM_VERSION: Final = "1.3.0"

# Three numbers, then an optional pre-release after "-" and build data after "+".
_VERSION = re.compile(
    r"v?(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?", re.ASCII
)


def parse_version(text: str) -> tuple[int, int, int, int]:
    """Return a sortable key for a version such as ``1.3.0``.

    The last number is 1 for a release and 0 for a pre-release (``-rc1``), which
    ranks below the release. Build data after ``+`` is ignored. Any other text
    raises ``ValueError``, so that the caller fails closed.
    """
    match = _VERSION.fullmatch(text.strip())
    if match is None:
        raise ValueError("not a version")
    major, minor, patch, pre_release, _build = match.groups()
    return int(major), int(minor), int(patch), int(pre_release is None)


def refusal(spec: DeviceSpec, platform: str, version: str) -> str | None:
    """Return why a clock must not be used, or ``None`` if it may be."""
    if platform != spec.platform:
        return f"the platform is {platform!r}, not {spec.platform!r}"
    try:
        found = parse_version(version)
    except ValueError:
        return "the firmware version cannot be read"
    if found < parse_version(MINIMUM_VERSION):
        return f"the firmware {version!r} is older than {MINIMUM_VERSION}"
    return None


def check_clock(client: AwtrixClient, spec: DeviceSpec) -> str | None:
    """Return why a clock must not be used, or ``None`` if it may be.

    This reads the capabilities and the version, which are the only requests
    that the check sends. A clock that does not answer, or answers with
    something unexpected, is refused too.
    """
    try:
        platform = client.device.capabilities().platform.id
        version = client.device.version()
    except AwtrixError as error:
        return (
            f"the clock did not give its platform and version ({type(error).__name__})"
        )
    return refusal(spec, platform, version)
