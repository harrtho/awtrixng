"""Tests of the size check of a body against awtrix-linux.

The body is sent to ``audio/play``, which changes nothing on the clock. The
program has no audio output, so a sound that it accepts is answered with 503.
Spaces after the JSON make the body as large as a test needs. A body that the
client refuses is never sent, so the largest body that a test sends has 8193 bytes.
"""

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    PayloadTooLargeError,
    UnavailableError,
)
from awtrixng._requests.base import Operation, RawContent, parse_ok
from awtrixng._requests.limits import LARGE_LIMIT, SMALL_LIMIT
from tests.clients import resolve

_SOUND = b'{"rtttl":"a:d=4,o=5,b=100:c"}'


def _play(size: int) -> Operation[None]:
    body = _SOUND + b" " * (size - len(_SOUND))
    return Operation(
        method="POST",
        path="/api/v1/audio/play",
        content=RawContent(body, "application/json"),
        parse=parse_ok,
    )


async def test_body_between_the_limits_is_sent(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    # The platform is read first and kept. awtrix-linux takes the body, which it
    # answers as it does a small one.
    clock._capability_cache.drop()
    with pytest.raises(UnavailableError) as error:
        await resolve(clock._send(_play(SMALL_LIMIT + 1)))

    assert error.value.status == 503
    assert error.value.code == "unavailable"
    capabilities = clock._capability_cache.value
    assert capabilities is not None
    assert capabilities.platform.id == "linux"


async def test_body_above_two_mebibytes_is_not_sent(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    with pytest.raises(PayloadTooLargeError) as error:
        await resolve(clock._send(_play(LARGE_LIMIT + 1)))

    # The program would answer with its own text, and with a size of its own.
    assert "it was not sent" in str(error.value)
    # The client still works.
    assert await resolve(clock.device.version()) is not None
