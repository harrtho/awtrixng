"""Whether a clock offers what a request needs. Nothing here does I/O."""

from typing import Final

from awtrixng._requests.base import Requirement
from awtrixng.exceptions import UnsupportedFeatureError
from awtrixng.models.capabilities import Capabilities
from awtrixng.models.payload import Payload

# The platforms whose features are known. A requirement for platforms does not
# exclude one that is not listed here, as newer firmware may know more.
_KNOWN_PLATFORMS: Final = frozenset({"esp32", "esp32s3", "tc002", "linux"})


# Layouts need the platform tc002 or linux. This is a rule of the platform and not
# of a flag: the flag ``layout`` of the capabilities concerns scripts. The
# platforms rest on a decision of the owner and on awtrix-linux, which took a
# layout; the upstream description does not give them for the other clocks. A
# platform that is not known sends the request.
LAYOUTS: Final = Requirement("layouts", platforms=frozenset({"tc002", "linux"}))


def layout_requirement(*payloads: Payload) -> Requirement | None:
    """Return the requirement of layouts if one of the payloads holds a layout."""
    return LAYOUTS if any(payload.layout is not None for payload in payloads) else None


def is_met(requirement: Requirement, capabilities: Capabilities) -> bool:
    """Return whether a clock has a platform and all flags of a requirement."""
    platform = capabilities.platform.id
    if (
        requirement.platforms
        and platform in _KNOWN_PLATFORMS
        and platform not in requirement.platforms
    ):
        return False
    if not requirement.flags:
        return True
    # By wire name, which also finds flags that the model does not have.
    answer = capabilities.model_dump(by_alias=True)
    return all(_is_true(answer, flag) for flag in requirement.flags)


def _is_true(answer: object, flag: str) -> bool:
    for key in flag.split("."):
        if not isinstance(answer, dict):
            return False
        answer = answer.get(key)
    return answer is True


def unsupported(
    requirement: Requirement, capabilities: Capabilities
) -> UnsupportedFeatureError:
    """Return the exception for a clock that lacks a feature."""
    return UnsupportedFeatureError(requirement.feature, capabilities.platform.id)
