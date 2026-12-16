"""Tests of the methods of ``activation`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. By the
upstream description the route ``/api/v1/activation`` exists only where the
capabilities report the flag ``activation``. A plain
container did not offer it: the platform was ``linux``, the capabilities had no
key ``activation``, and a GET, a PUT with ``{"consent": false}``, a POST and a
DELETE were answered with 404 and the code ``notFound``. The library raised
``UnsupportedFeatureError`` for ``get`` and ``set(False)`` after it had read the
capabilities, and sent nothing else.

A program with the flag was not observed. Started with ``--activation-id`` and no
``--supervisor-fd`` it wrote ``--activation-id requires --supervisor-fd`` to its
error output and exited with the status 2. Started with ``--supervisor-fd 103``
as well, with no such descriptor, it wrote ``Supervisor channel refused:
descriptor is not a SOCK_SEQPACKET socket`` and exited with the status 2. No
supervisor channel was available, so the route could not be probed, and its
answers (``{"consent": null}``, 422 and 507) are the upstream description and were
not seen.

A program that has the route would report once to the AWTRIX Hub, a third party,
if it was told ``true``, which cannot be taken back. No test here sends ``true`` in
any request, and every test is skipped if the target answers the route with
anything but 404. A real clock is never reached.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    UnsupportedFeatureError,
)
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/activation"
_CAPABILITIES = "/api/v1/capabilities"
_FEATURE = "the activation answer"


@pytest.fixture(scope="module", autouse=True)
def _has_no_activation(linux_url: str) -> None:
    """Skip every test unless the target has no route for the activation."""
    try:
        answer = httpx.get(f"{linux_url}{_PATH}", timeout=10)
    except httpx.HTTPError:
        pytest.fail("the target cannot be asked for the route of the activation")
    if answer.status_code != 404:
        pytest.skip("the target has an activation, which must not be changed")


class _Recorded:
    """The requests that a client sent, as method and path."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []


class _SyncTransport(httpx.BaseTransport):
    def __init__(self, recorded: _Recorded) -> None:
        self._inner = httpx.HTTPTransport()
        self._recorded = recorded

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._recorded.sent.append((request.method, request.url.path))
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class _AsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, recorded: _Recorded) -> None:
        self._inner = httpx.AsyncHTTPTransport()
        self._recorded = recorded

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self._recorded.sent.append((request.method, request.url.path))
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


@pytest.fixture(params=["sync", "async"])
async def plain(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[tuple[_Clock, _Recorded]]:
    """Return a client that reports what the program reports, with its requests."""
    recorded = _Recorded()
    if request.param == "sync":
        with AwtrixClient(linux_url, transport=_SyncTransport(recorded)) as sync:
            yield sync, recorded
    else:
        async with AsyncAwtrixClient(
            linux_url, transport=_AsyncTransport(recorded)
        ) as asynchronous:
            yield asynchronous, recorded


def _calls(clock: _Clock) -> list[Any]:
    # Only False is ever given: the answer True cannot be taken back.
    return [lambda: clock.activation.get(), lambda: clock.activation.set(False)]


def test_the_capabilities_name_the_platform_linux_and_no_flag(linux_url: str) -> None:
    answer = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json()

    assert answer["platform"]["id"] == "linux"
    assert "activation" not in answer


@pytest.mark.parametrize("index", [0, 1], ids=["get", "set"])
async def test_a_call_is_an_unsupported_feature_and_sends_only_the_capabilities(
    plain: tuple[_Clock, _Recorded], index: int
) -> None:
    clock, recorded = plain

    with pytest.raises(UnsupportedFeatureError) as caught:
        await resolve(_calls(clock)[index]())

    assert (caught.value.feature, caught.value.platform) == (_FEATURE, "linux")
    assert recorded.sent == [("GET", _CAPABILITIES)]


@pytest.mark.parametrize(
    ("method", "body"),
    [
        ("GET", None),
        ("DELETE", None),
        ("POST", None),
        ("PUT", {"consent": False}),
    ],
)
def test_a_raw_request_is_answered_with_404(
    linux_url: str, method: str, body: dict[str, bool] | None
) -> None:
    # The body never holds true: a program with the route would act on it.
    answer = httpx.request(method, f"{linux_url}{_PATH}", json=body, timeout=10)

    assert answer.status_code == 404
    assert answer.json() == {"error": {"code": "notFound", "message": "unknown route"}}
