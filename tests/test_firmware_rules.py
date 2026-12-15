"""Tests of the rules for confirming a firmware update, without any clients."""

import logging
import math

import pytest

from awtrixng import (
    AuthenticationError,
    ConnectionFailed,
    DeviceBusyError,
    FirmwareUpdateError,
    FirmwareUpdateResult,
    ForbiddenError,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._firmware import (
    TOLERATED_POLLING,
    Confirmation,
    check_arguments,
)
from awtrixng._waiting import ATTEMPT_TIMEOUT, EmptyVersionError
from awtrixng.models.state import DeviceState

# A text that is no real error of a clock, and that no other value of a test holds.
_MARK = "FWRULEMARK-3301-hb"


def _state(
    version: str = "1.2.0",
    uptime: int | None = 500,
    update: dict[str, str] | None = None,
) -> DeviceState:
    body: dict[str, object] = {"version": version, "uid": "u"}
    if uptime is not None:
        body["uptimeSeconds"] = uptime
    if update is not None:
        body["update"] = update
    return DeviceState.model_validate(body)


def _confirmation(
    before: DeviceState | None = None,
    timeout: float = 300.0,
    interval: float = 1.0,
    now: float = 100.0,
) -> Confirmation:
    return Confirmation(before or _state(), timeout=timeout, interval=interval, now=now)


# Arguments.


@pytest.mark.parametrize(
    ("timeout", "interval"), [(300, 1), (0.5, 0.1), (10.0, 20.0), (1e5, 1)]
)
def test_usable_arguments_are_accepted(timeout: float, interval: float) -> None:
    check_arguments(timeout=timeout, interval=interval)


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [True, False, "1", [1], b"1", None])
def test_an_argument_of_the_wrong_type_raises_type_error(
    name: str, value: object
) -> None:
    arguments: dict[str, object] = {"timeout": 1.0, "interval": 1.0, name: value}

    with pytest.raises(TypeError, match=name) as error:
        check_arguments(**arguments)  # type: ignore[arg-type]

    assert repr(value) not in str(error.value) or value is None


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [0, 0.0, -1, math.nan, math.inf, -math.inf, 1e100])
def test_an_argument_out_of_range_raises_value_error(name: str, value: float) -> None:
    arguments = {"timeout": 1.0, "interval": 1.0, name: value}

    with pytest.raises(ValueError, match=name) as error:
        check_arguments(**arguments)

    assert all(shown not in str(error.value) for shown in ("nan", "inf", "e+100"))


# Confirming.


def test_another_version_confirms_the_update() -> None:
    verdict = _confirmation().observe(_state("1.3.0", uptime=5))

    assert verdict == FirmwareUpdateResult("1.2.0", "1.3.0")


def test_another_version_confirms_without_an_uptime() -> None:
    verdict = _confirmation(_state(uptime=None)).observe(_state("1.3.0", uptime=None))

    assert verdict == FirmwareUpdateResult("1.2.0", "1.3.0")


def test_a_lower_uptime_confirms_the_same_version() -> None:
    verdict = _confirmation().observe(_state("1.2.0", uptime=3))

    assert verdict == FirmwareUpdateResult("1.2.0", "1.2.0")


@pytest.mark.parametrize("uptime", [500, 501, 100000])
def test_an_uptime_that_did_not_fall_does_not_confirm(uptime: int) -> None:
    assert _confirmation().observe(_state("1.2.0", uptime=uptime)) is None


def test_an_uptime_without_a_reference_does_not_confirm() -> None:
    assert _confirmation(_state(uptime=None)).observe(_state(uptime=1)) is None
    assert _confirmation().observe(_state(uptime=None)) is None


def test_nothing_changed_keeps_waiting() -> None:
    confirmation = _confirmation()

    for _ in range(5):
        assert confirmation.observe(_state()) is None


@pytest.mark.parametrize("state", ["applying", "boot-pending", "confirmed", "idle"])
def test_a_state_of_the_update_alone_does_not_confirm(state: str) -> None:
    verdict = _confirmation().observe(_state(update={"state": state}))

    assert verdict is None


def test_a_confirmed_update_with_the_new_version_is_confirmed_by_the_version() -> None:
    verdict = _confirmation().observe(
        _state("1.3.0", 4, update={"state": "boot-pending", "release": "1.3.0"})
    )

    assert verdict == FirmwareUpdateResult("1.2.0", "1.3.0")


# Failing.


def test_a_failed_update_is_reported() -> None:
    verdict = _confirmation().observe(
        _state(update={"state": "failed", "error": _MARK})
    )

    assert isinstance(verdict, FirmwareUpdateError)
    assert verdict.reason == "failed"
    assert verdict.previous_version == "1.2.0"
    assert verdict.version == "1.2.0"
    assert verdict.update_error == _MARK
    assert _MARK not in str(verdict)


def test_a_failed_update_wins_over_another_version() -> None:
    verdict = _confirmation().observe(
        _state("1.3.0", 3, update={"state": "failed", "error": "x"})
    )

    assert isinstance(verdict, FirmwareUpdateError)
    assert verdict.reason == "failed"
    assert verdict.version == "1.3.0"


def test_a_failure_without_an_error_text_has_none() -> None:
    verdict = _confirmation().observe(_state(update={"state": "failed"}))

    assert isinstance(verdict, FirmwareUpdateError)
    assert verdict.update_error is None


_STALE = {"state": "failed", "release": "1.1.0", "error": "old"}


def test_a_failed_state_from_before_does_not_fail_the_update() -> None:
    confirmation = _confirmation(_state(update=_STALE))

    for _ in range(3):
        assert confirmation.observe(_state(update=_STALE)) is None


def test_a_stale_failed_state_does_not_hide_a_new_version() -> None:
    confirmation = _confirmation(_state(update=_STALE))

    verdict = confirmation.observe(_state("1.3.0", 3, update={"state": "confirmed"}))

    assert verdict == FirmwareUpdateResult("1.2.0", "1.3.0")


def test_a_stale_failed_state_with_another_new_version_is_no_failure() -> None:
    verdict = _confirmation(_state(update=_STALE)).observe(
        _state("1.3.0", 3, update=_STALE)
    )

    assert verdict == FirmwareUpdateResult("1.2.0", "1.3.0")


@pytest.mark.parametrize(
    "update",
    [
        {"state": "failed", "release": "1.3.0", "error": "old"},
        {"state": "failed", "release": "1.1.0", "error": "other"},
        {"state": "failed", "release": "1.1.0"},
        {"state": "failed", "error": "old"},
    ],
)
def test_a_failed_state_with_another_release_or_error_is_new(
    update: dict[str, str],
) -> None:
    verdict = _confirmation(_state(update=_STALE)).observe(_state(update=update))

    assert isinstance(verdict, FirmwareUpdateError)
    assert verdict.reason == "failed"


def test_a_failed_state_counts_after_another_state_was_seen() -> None:
    confirmation = _confirmation(_state(update=_STALE))

    assert confirmation.observe(_state(update={"state": "applying"})) is None
    verdict = confirmation.observe(_state(update=_STALE))

    assert isinstance(verdict, FirmwareUpdateError)


def test_a_failed_state_counts_after_a_state_without_an_update_object() -> None:
    confirmation = _confirmation(_state(update=_STALE))

    assert confirmation.observe(_state()) is None
    assert isinstance(confirmation.observe(_state(update=_STALE)), FirmwareUpdateError)


@pytest.mark.parametrize("error", [ConnectionFailed("x"), RequestTimeout("x")])
def test_a_failed_state_counts_after_the_clock_was_gone(error: Exception) -> None:
    confirmation = _confirmation(_state(update=_STALE))
    confirmation.failed(error)

    assert isinstance(confirmation.observe(_state(update=_STALE)), FirmwareUpdateError)


def test_a_busy_clock_does_not_make_a_stale_failed_state_new() -> None:
    confirmation = _confirmation(_state(update=_STALE))
    confirmation.failed(DeviceBusyError(503))

    assert confirmation.observe(_state(update=_STALE)) is None


# Errors while asking.


@pytest.mark.parametrize(
    "error",
    [
        ConnectionFailed("x"),
        RequestTimeout("x"),
        DeviceBusyError(503),
        EmptyVersionError("x"),
        InvalidResponseError("x"),
    ],
)
def test_these_errors_keep_the_confirmation_going(error: Exception) -> None:
    assert isinstance(error, TOLERATED_POLLING)


@pytest.mark.parametrize(
    "error", [AuthenticationError(401), ForbiddenError(403), ValueError("x")]
)
def test_other_errors_are_not_tolerated(error: Exception) -> None:
    assert not isinstance(error, TOLERATED_POLLING)


def test_the_last_error_is_the_cause_of_a_timeout() -> None:
    confirmation = _confirmation()
    first, last = ConnectionFailed("first"), RequestTimeout("last")
    confirmation.failed(first)
    confirmation.failed(last)

    error = confirmation.expired()

    assert error.__cause__ is last


def test_without_an_error_a_timeout_has_no_cause() -> None:
    assert _confirmation().expired().__cause__ is None


def test_the_cause_of_a_failure_is_the_last_error() -> None:
    confirmation = _confirmation()
    cause = ConnectionFailed("x")
    confirmation.failed(cause)

    verdict = confirmation.observe(_state(update={"state": "failed"}))

    assert isinstance(verdict, FirmwareUpdateError)
    assert verdict.__cause__ is cause


# The deadline.


def test_a_timeout_says_that_the_update_was_not_confirmed() -> None:
    confirmation = _confirmation(_state("1.2.0"))
    confirmation.observe(_state("1.2.0", 600, update={"state": "applying"}))

    error = confirmation.expired()

    assert error.reason == "not_confirmed"
    assert error.previous_version == "1.2.0"
    assert error.version == "1.2.0"
    assert error.update_error is None


def test_a_timeout_before_any_state_has_no_version() -> None:
    assert _confirmation().expired().version is None


def test_a_timeout_keeps_the_last_error_text_out_of_its_text() -> None:
    confirmation = _confirmation()
    confirmation.observe(_state(update={"state": "applying", "error": _MARK}))

    error = confirmation.expired()

    assert error.update_error == _MARK
    assert _MARK not in str(error)
    assert _MARK not in repr(error)


def test_the_deadline_counts_from_the_end_of_the_upload() -> None:
    confirmation = _confirmation(timeout=10.0, now=100.0)

    assert confirmation.pause(109.0) == 1.0
    assert confirmation.pause(110.0) is None
    assert confirmation.pause(111.0) is None
    assert confirmation.attempt_timeout(10.0, 109.9) == pytest.approx(0.1)
    assert confirmation.attempt_timeout(10.0, 110.0) is None


def test_the_pause_is_the_interval_or_what_is_left() -> None:
    confirmation = _confirmation(timeout=10.0, interval=3.0, now=100.0)

    assert confirmation.pause(100.0) == 3.0
    assert confirmation.pause(108.5) == pytest.approx(1.5)


@pytest.mark.parametrize(
    ("client_timeout", "now", "expected"),
    [
        (10.0, 100.0, ATTEMPT_TIMEOUT),
        (2.0, 100.0, 2.0),
        (10.0, 297.0, 3.0),
        (10.0, 299.5, 0.5),
        (0.25, 299.9, pytest.approx(0.1)),
    ],
)
def test_an_attempt_is_capped_at_five_seconds(
    client_timeout: float, now: float, expected: float
) -> None:
    confirmation = _confirmation(timeout=200.0, now=100.0)

    assert confirmation.attempt_timeout(client_timeout, now) == expected


def test_the_cap_is_five_seconds() -> None:
    assert ATTEMPT_TIMEOUT == 5.0


@pytest.mark.parametrize("now", [100.0, 150.0, 299.99])
def test_the_timeout_of_an_attempt_is_always_positive(now: float) -> None:
    timeout = _confirmation(timeout=200.0).attempt_timeout(10.0, now)

    assert timeout is not None
    assert timeout > 0


def test_a_failed_attempt_is_logged_without_its_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    confirmation = _confirmation()

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        confirmation.failed(ConnectionFailed(_MARK))

    assert "ConnectionFailed" in caplog.text
    assert _MARK not in caplog.text
