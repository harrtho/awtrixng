"""Tests of the check that keeps the integration tests away from real clocks.

Nothing here uses the network: a mock transport answers in place of the clock.
"""

import httpx
import pytest

from awtrixng import AuthenticationError, ConnectionFailed
from tests.clients import error_answer
from tests.integration.guard import ALLOW_REMOTE, RefusedTargetError, check_target

_THIS_COMPUTER = [
    "http://127.0.0.1:8080",
    "127.0.0.1",
    "127.20.30.40:9000",
    "localhost",
    "http://LocalHost:8080/",
    "[::1]:8080",
]
_OTHER_HOSTS = [
    "http://clock.invalid",
    "awtrix.local:8080",
    "192.168.1.20",
    "10.0.0.7:8080",
    "0.0.0.0:8080",
    "[fe80::1]",
    "[::]",
    # Names that only look like this computer.
    "127.0.0.1.invalid",
    "localhost.invalid",
    "localhost.",
    # Short forms of addresses are not taken for what they may stand for.
    "127.1",
    "2130706433",
]


class _Clock:
    """Answers in place of a clock and notes the paths that it was asked for."""

    def __init__(self, answer: httpx.Response) -> None:
        self.paths: list[str] = []
        self._answer = answer
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        return self._answer


def _platform(name: str) -> _Clock:
    return _Clock(httpx.Response(200, json={"platform": {"id": name}}))


@pytest.mark.parametrize("url", _THIS_COMPUTER)
def test_linux_on_this_computer_is_accepted(url: str) -> None:
    clock = _platform("linux")

    check_target(url, allow_remote=False, transport=clock.transport)

    assert clock.paths == ["/api/v1/capabilities"]


@pytest.mark.parametrize("url", _OTHER_HOSTS)
def test_other_host_is_refused_before_any_request(url: str) -> None:
    clock = _platform("linux")

    with pytest.raises(RefusedTargetError, match=ALLOW_REMOTE):
        check_target(url, allow_remote=False, transport=clock.transport)

    assert clock.paths == []


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1@clock.invalid", "https://127.0.0.1", "127.0.0.1/path", ""],
)
def test_address_that_no_client_takes_is_refused(url: str) -> None:
    clock = _platform("linux")

    with pytest.raises(ValueError, match="host must be"):
        check_target(url, allow_remote=False, transport=clock.transport)

    assert clock.paths == []


def test_other_host_can_be_allowed() -> None:
    clock = _platform("linux")

    check_target("clock.invalid", allow_remote=True, transport=clock.transport)

    assert clock.paths == ["/api/v1/capabilities"]


@pytest.mark.parametrize(
    ("url", "allow_remote"), [("127.0.0.1", False), ("clock.invalid", True)]
)
@pytest.mark.parametrize(
    "platform", ["tc002", "esp32", "esp32s3", "Linux", "linux2", "unheard-of", ""]
)
def test_other_platform_is_refused(url: str, allow_remote: bool, platform: str) -> None:
    clock = _platform(platform)

    with pytest.raises(RefusedTargetError, match="not 'linux'"):
        check_target(url, allow_remote=allow_remote, transport=clock.transport)

    # Nothing but the capabilities was asked for.
    assert clock.paths == ["/api/v1/capabilities"]


def test_clock_that_does_not_let_the_guard_read_is_refused() -> None:
    clock = _Clock(error_answer(401, "unauthorized"))

    with pytest.raises(AuthenticationError):
        check_target("127.0.0.1", allow_remote=False, transport=clock.transport)

    assert clock.paths == ["/api/v1/capabilities"]


def test_clock_that_cannot_be_reached_is_refused() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ConnectionFailed):
        check_target(
            "127.0.0.1", allow_remote=False, transport=httpx.MockTransport(fail)
        )
