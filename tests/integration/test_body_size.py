"""Tests of the size check of a body against awtrix-linux.

The body is sent to ``audio/play``, which changes nothing on the clock. The
program has no audio output, so a sound that it accepts is answered with 503.
Spaces after the JSON make the body as large as a test needs.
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


@pytest.mark.parametrize("size", [LARGE_LIMIT, LARGE_LIMIT + 1, 3 * 1024 * 1024])
async def test_body_above_two_mebibytes_is_sent(
    clock: AwtrixClient | AsyncAwtrixClient, size: int
) -> None:
    # awtrix-linux is exempt from the cap of 2 MiB: it takes the body, which it
    # answers as it does a small one.
    with pytest.raises(UnavailableError) as error:
        await resolve(clock._send(_play(size)))

    assert error.value.status == 503
    assert error.value.code == "unavailable"


async def test_body_above_what_the_clock_takes_is_answered_with_413(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    with pytest.raises(PayloadTooLargeError) as error:
        await resolve(clock._send(_play(16 * 1024 * 1024)))

    # The text is the answer of the program, as the client did not refuse it.
    assert "it was not sent" not in str(error.value)
    assert error.value.status == 413
    assert error.value.code == "payloadTooLarge"
    # The client still works.
    assert await resolve(clock.device.version()) is not None
