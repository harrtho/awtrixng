"""Whether a clock offers what a request needs. Nothing here does I/O."""

from typing import Final

from awtrixng._requests.base import Requirement
from awtrixng.exceptions import UnsupportedFeatureError
from awtrixng.models.capabilities import Capabilities
from awtrixng.models.payload import Payload
from awtrixng.models.types import _INT32_MAX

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


# A duration above 2147483647 ms needs the platform linux. The upstream firmware
# keeps durationMs and lifetimeMs in a long (src/core/payload/AppSpec.h:95,97)
# and fills it by a static_cast from a long long
# (src/core/payload/PayloadParser.cpp:353-357). A long has 32 bits in both ESP32
# builds, which compile core/ (platformio.ini:118,180), and in the TC002 build,
# which is 32-bit ARM (cmake/toolchains/tc002-common.cmake:11-12,
# tc002-musl.cmake:7). A larger value is cut to 32 bits there, so it can turn
# negative or small. This comes from the firmware source and was not tried on a
# clock. awtrix-linux usually runs on a 64-bit host; a 32-bit host is not
# protected, as its platform is linux all the same. A platform that is not known
# sends the request. A platform that is added to _KNOWN_PLATFORMS later must be
# added here if it takes such values, or the request is refused for it.
LONG_DURATIONS: Final = Requirement(
    "a duration_ms or lifetime_ms above 2147483647 ms",
    platforms=frozenset({"linux"}),
)

# The wire names of the durations that the firmware keeps in a long.
_LONG_FIELDS: Final = ("durationMs", "lifetimeMs")


def duration_requirements(*bodies: object) -> tuple[Requirement, ...]:
    """Return ``(LONG_DURATIONS,)`` if a dumped body holds a duration that needs it.

    That is a ``durationMs`` or ``lifetimeMs`` above 2147483647. A body that is
    not a ``dict`` holds none. The result is meant for ``also_requires``.
    """
    for body in bodies:
        if not isinstance(body, dict):
            continue
        for field in _LONG_FIELDS:
            value = body.get(field)
            if isinstance(value, int) and value > _INT32_MAX:
                return (LONG_DURATIONS,)
    return ()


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
