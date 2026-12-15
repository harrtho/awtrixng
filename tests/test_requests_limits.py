"""Tests of the policy for the size of a request body."""

from typing import Any

import pytest

from awtrixng import PayloadTooLargeError
from awtrixng._requests.base import BodyLimit, Operation, parse_ok
from awtrixng._requests.limits import (
    LARGE_LIMIT,
    SMALL_LIMIT,
    SizeCheck,
    check_size,
    payload_too_large,
    takes_body,
)


def test_limits_are_the_documented_sizes() -> None:
    assert SMALL_LIMIT == 8192
    assert LARGE_LIMIT == 2097152


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, SizeCheck.SEND),
        (SMALL_LIMIT - 1, SizeCheck.SEND),
        (SMALL_LIMIT, SizeCheck.SEND),
        (SMALL_LIMIT + 1, SizeCheck.ASK_PLATFORM),
        (LARGE_LIMIT - 1, SizeCheck.ASK_PLATFORM),
        (LARGE_LIMIT, SizeCheck.ASK_PLATFORM),
        (LARGE_LIMIT + 1, SizeCheck.ASK_PLATFORM),
        (10 * LARGE_LIMIT, SizeCheck.ASK_PLATFORM),
    ],
)
def test_platform_policy(size: int, expected: SizeCheck) -> None:
    assert check_size(BodyLimit.PLATFORM, size) is expected


@pytest.mark.parametrize("size", [0, SMALL_LIMIT + 1, LARGE_LIMIT + 1, 10**9])
def test_policy_none_sends_everything(size: int) -> None:
    assert check_size(BodyLimit.NONE, size) is SizeCheck.SEND


@pytest.mark.parametrize(
    ("limit", "size", "expected"),
    [
        (1, 0, SizeCheck.SEND),
        (1, 1, SizeCheck.SEND),
        (1, 2, SizeCheck.REFUSE),
        (1024, 1023, SizeCheck.SEND),
        (1024, 1024, SizeCheck.SEND),
        (1024, 1025, SizeCheck.REFUSE),
        (16384, 8193, SizeCheck.SEND),
        (16384, 16385, SizeCheck.REFUSE),
    ],
)
def test_fixed_policy_needs_no_platform(
    limit: int, size: int, expected: SizeCheck
) -> None:
    assert check_size(limit, size) is expected


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("esp32", False),
        ("esp32s3", False),
        ("tc002", True),
        ("linux", True),
        ("somethingNew", True),
        ("", True),
        (None, True),
    ],
)
@pytest.mark.parametrize("size", [SMALL_LIMIT + 1, LARGE_LIMIT])
def test_platforms_that_take_a_body_up_to_two_mebibytes(
    platform: str | None, expected: bool, size: int
) -> None:
    assert takes_body(platform, size) is expected


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("esp32", False),
        ("esp32s3", False),
        ("tc002", False),
        ("linux", True),
        ("somethingNew", False),
        ("", False),
        (None, False),
    ],
)
@pytest.mark.parametrize("size", [LARGE_LIMIT + 1, 8 * 1024 * 1024])
def test_only_linux_takes_a_body_above_two_mebibytes(
    platform: str | None, expected: bool, size: int
) -> None:
    assert takes_body(platform, size) is expected


def test_error_for_a_body_above_the_limit_of_a_platform() -> None:
    error = payload_too_large(BodyLimit.PLATFORM, 9000, "esp32")

    assert isinstance(error, PayloadTooLargeError)
    assert (error.status, error.code, error.field) == (413, "payloadTooLarge", None)
    assert error.message == (
        "the request body has 9000 bytes, more than the 8192 bytes that "
        "platform esp32 takes; it was not sent"
    )


def test_error_for_a_body_above_the_cap_of_a_platform() -> None:
    error = payload_too_large(BodyLimit.PLATFORM, 2097153, "tc002")

    assert error.message == (
        "the request body has 2097153 bytes, more than the 2097152 bytes "
        "that platform tc002 takes; it was not sent"
    )


def test_error_for_a_body_above_what_the_client_sends() -> None:
    error = payload_too_large(BodyLimit.PLATFORM, 2097153)

    assert error.message == (
        "the request body has 2097153 bytes, more than the 2097152 bytes "
        "that this client sends; it was not sent"
    )


def test_error_for_a_fixed_limit() -> None:
    error = payload_too_large(1024, 1025)

    assert error.message == (
        "the request body has 1025 bytes, more than the 1024 bytes that "
        "this request takes; it was not sent"
    )


@pytest.mark.parametrize("limit", [BodyLimit.PLATFORM, BodyLimit.NONE, 1, 16384])
def test_operation_accepts_a_body_limit(limit: BodyLimit | int) -> None:
    operation = Operation(method="PUT", path="/a", parse=parse_ok, body_limit=limit)

    assert operation.body_limit == limit


@pytest.mark.parametrize("limit", [0, -1, True, False, 1.5, "8192"])
def test_operation_rejects_a_body_limit_that_is_no_size(limit: Any) -> None:
    with pytest.raises(ValueError, match="a body limit must be"):
        Operation(method="PUT", path="/a", parse=parse_ok, body_limit=limit)
