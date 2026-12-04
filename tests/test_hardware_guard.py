"""Tests for the check of a clock before the hardware tests use it.

The clock is a ``MockTransport``, so nothing here is sent anywhere.
"""

import httpx
import pytest

from awtrixng import AwtrixClient
from tests.hardware.config import TC001, TC002, DeviceSpec
from tests.hardware.guard import check_clock, parse_version, refusal


def _clock(platform: str, version: str | None) -> AwtrixClient:
    """Return a client of a clock with this platform and firmware version."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json={"platform": {"id": platform}})
        if request.url.path == "/api/v1/version" and version is not None:
            return httpx.Response(200, json={"version": version})
        return httpx.Response(503, json={"error": {"code": "busy", "message": "x"}})

    return AwtrixClient(
        "clock.invalid",
        transport=httpx.MockTransport(handler),
        max_retries=0,
    )


def test_versions_are_ordered_by_their_numbers() -> None:
    ordered = ["1.2.9", "1.3.0", "1.3.1", "1.10.0", "2.0.0"]

    assert [parse_version(v) for v in ordered] == sorted(
        parse_version(v) for v in ordered
    )
    assert parse_version("v1.3.0") == parse_version("1.3.0")
    assert parse_version("1.3.0+build5") == parse_version("1.3.0")


def test_a_pre_release_ranks_below_its_release() -> None:
    assert parse_version("1.3.0-rc1") < parse_version("1.3.0")
    assert parse_version("1.3.1-rc1") > parse_version("1.3.0")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "1.3",
        "one.two.three",
        "x1.3.0",
        "1.3.",
        "\n",
        "1.3.1 garbage",
        "1.3.0-",
        "1.3.0+",
        "1.3.0.1",
        "1.3.0-rc 1",
        "1.3.0\n2",
    ],
)
def test_text_that_is_no_version_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="not a version"):
        parse_version(text)


@pytest.mark.parametrize(
    ("spec", "platform", "version"),
    [
        (TC001, "esp32", "1.3.0"),
        (TC002, "tc002", "1.10.0"),
        (TC001, "esp32", "1.3.0\n"),
    ],
)
def test_a_clock_of_the_expected_model_and_firmware_is_accepted(
    spec: DeviceSpec, platform: str, version: str
) -> None:
    assert refusal(spec, platform, version) is None


@pytest.mark.parametrize(
    ("spec", "platform", "version", "reason"),
    [
        (TC001, "linux", "1.3.0", "'linux'"),
        (TC001, "tc002", "1.3.0", "'tc002'"),
        (TC002, "esp32", "1.3.0", "'esp32'"),
        (TC002, "esp32s3", "1.3.0", "'esp32s3'"),
        (TC001, "esp32", "1.2.9", "'1.2.9' is older"),
        (TC001, "esp32", "1.3.0-rc1", "'1.3.0-rc1' is older"),
        (TC001, "esp32", "unknown", "cannot be read"),
        (TC001, "esp32", "", "cannot be read"),
    ],
)
def test_other_clocks_are_refused_and_the_reason_is_given(
    spec: DeviceSpec, platform: str, version: str, reason: str
) -> None:
    refused = refusal(spec, platform, version)

    assert refused is not None
    assert reason in refused


def test_a_clock_that_is_read_is_checked() -> None:
    with _clock("esp32", "1.3.0") as clock:
        assert check_clock(clock, TC001) is None
    with _clock("linux", "1.3.0") as clock:
        assert check_clock(clock, TC001) is not None
    with _clock("tc002", "1.2.0") as clock:
        assert check_clock(clock, TC002) is not None


def test_a_clock_that_does_not_answer_is_refused() -> None:
    with _clock("esp32", None) as clock:
        refused = check_clock(clock, TC001)

    assert refused is not None
    assert "did not give" in refused


def test_a_clock_that_is_not_reached_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    transport = httpx.MockTransport(handler)
    with AwtrixClient("clock.invalid", transport=transport, max_retries=0) as clock:
        refused = check_clock(clock, TC001)

    assert refused is not None
    assert "ConnectionFailed" in refused
    assert "clock.invalid" not in refused
