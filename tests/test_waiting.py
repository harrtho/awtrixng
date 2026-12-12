"""Tests of the rules for waiting until a clock answers, without any clients."""

import logging
import math

import pytest

from awtrixng import (
    AuthenticationError,
    ConnectionFailed,
    DeviceBusyError,
    InvalidResponseError,
    RequestTimeout,
)
from awtrixng._waiting import (
    ATTEMPT_TIMEOUT,
    TOLERATED,
    EmptyVersionError,
    Waiting,
    check_arguments,
)


def _waiting(
    timeout: float = 10.0,
    interval: float = 1.0,
    wait_for_offline: float = 0.0,
    now: float = 100.0,
) -> Waiting:
    return Waiting(
        timeout=timeout,
        interval=interval,
        wait_for_offline=wait_for_offline,
        now=now,
    )


@pytest.mark.parametrize(
    ("timeout", "interval", "wait_for_offline"),
    [(120, 1, 0), (0.5, 0.1, 0.0), (10.0, 20.0, 9.5), (10, 1, 0.001)],
)
def test_usable_arguments_are_accepted(
    timeout: float, interval: float, wait_for_offline: float
) -> None:
    check_arguments(
        timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
    )


@pytest.mark.parametrize("name", ["timeout", "interval", "wait_for_offline"])
@pytest.mark.parametrize("value", [True, "1", None, [1]])
def test_an_argument_of_the_wrong_type_raises_type_error(
    name: str, value: object
) -> None:
    arguments: dict[str, object] = {
        "timeout": 10.0,
        "interval": 1.0,
        "wait_for_offline": 0.0,
        name: value,
    }

    with pytest.raises(TypeError, match=name):
        check_arguments(**arguments)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf, -math.inf, 1e100])
def test_a_duration_that_cannot_be_used_raises_value_error(
    name: str, value: float
) -> None:
    arguments = {"timeout": 10.0, "interval": 1.0, "wait_for_offline": 0.0}
    arguments[name] = value

    with pytest.raises(ValueError, match=name):
        check_arguments(**arguments)


@pytest.mark.parametrize("value", [-1, -0.001, math.nan, math.inf, 10, 10.0, 11])
def test_wait_for_offline_must_be_zero_or_more_and_less_than_timeout(
    value: float,
) -> None:
    with pytest.raises(ValueError, match="wait_for_offline"):
        check_arguments(timeout=10.0, interval=1.0, wait_for_offline=value)


def test_the_first_attempt_may_use_the_attempt_limit() -> None:
    waiting = _waiting(timeout=120.0)

    assert waiting.attempt_timeout(10.0, now=100.0) == ATTEMPT_TIMEOUT


def test_a_short_timeout_of_the_client_limits_an_attempt() -> None:
    waiting = _waiting(timeout=120.0)

    assert waiting.attempt_timeout(2.0, now=100.0) == 2.0


def test_the_time_left_limits_an_attempt() -> None:
    waiting = _waiting(timeout=10.0)

    assert waiting.attempt_timeout(10.0, now=108.5) == pytest.approx(1.5)


@pytest.mark.parametrize("now", [110.0, 110.5])
def test_no_attempt_is_made_when_time_is_up(now: float) -> None:
    assert _waiting(timeout=10.0).attempt_timeout(10.0, now=now) is None


def test_the_pause_is_the_interval() -> None:
    assert _waiting(interval=2.0).pause(now=101.0) == 2.0


def test_the_pause_is_cut_to_the_time_left() -> None:
    assert _waiting(timeout=10.0, interval=4.0).pause(now=107.0) == pytest.approx(3.0)


def test_there_is_no_pause_when_time_is_up() -> None:
    assert _waiting(timeout=10.0).pause(now=110.0) is None


def test_a_first_answer_ends_a_wait_without_the_first_phase() -> None:
    assert _waiting().answered(now=100.0) is True


def test_answers_do_not_end_the_first_phase_before_its_time() -> None:
    waiting = _waiting(interval=1.0, wait_for_offline=2.0)

    assert waiting.answered(now=100.0) is False
    assert waiting.pause(now=100.0) == 1.0
    assert waiting.answered(now=101.0) is False
    assert waiting.pause(now=101.0) == 1.0
    assert waiting.answered(now=102.0) is True


def test_the_pause_in_the_first_phase_ends_when_the_phase_ends() -> None:
    waiting = _waiting(interval=5.0, wait_for_offline=2.0)

    assert waiting.answered(now=100.0) is False
    assert waiting.pause(now=100.0) == 2.0


@pytest.mark.parametrize("error", [ConnectionFailed("x"), RequestTimeout("x")])
def test_a_clock_that_is_gone_ends_the_first_phase(error: Exception) -> None:
    waiting = _waiting(wait_for_offline=5.0)

    waiting.failed(error)

    assert waiting.answered(now=100.5) is True


@pytest.mark.parametrize(
    "error", [DeviceBusyError(503, "serviceBusy"), EmptyVersionError("x")]
)
def test_a_busy_clock_does_not_end_the_first_phase(error: Exception) -> None:
    waiting = _waiting(wait_for_offline=5.0)

    waiting.failed(error)

    assert waiting.answered(now=100.5) is False


def test_the_first_phase_ends_by_time_after_a_busy_answer() -> None:
    waiting = _waiting(interval=1.0, wait_for_offline=2.0)
    waiting.failed(DeviceBusyError(503, "serviceBusy"))

    assert waiting.pause(now=102.0) == 1.0
    assert waiting.answered(now=103.0) is True


def test_the_wait_expires_with_the_last_error_as_cause() -> None:
    waiting = _waiting(timeout=10.0)
    first, last = ConnectionFailed("first"), RequestTimeout("last")
    waiting.failed(first)
    waiting.failed(last)

    error = waiting.expired()

    assert type(error) is RequestTimeout
    assert str(error) == "the clock did not come online within 10 seconds"
    assert error.__cause__ is last


def test_the_message_names_a_fractional_timeout() -> None:
    assert "within 0.5 seconds" in str(_waiting(timeout=0.5).expired())


def test_the_wait_expires_without_cause_if_nothing_failed() -> None:
    assert _waiting().expired().__cause__ is None


@pytest.mark.parametrize(
    "error",
    [
        ConnectionFailed("x"),
        RequestTimeout("x"),
        DeviceBusyError(503, "serviceBusy"),
        EmptyVersionError("x"),
    ],
)
def test_these_errors_are_tolerated(error: Exception) -> None:
    assert isinstance(error, TOLERATED)


@pytest.mark.parametrize(
    "error", [AuthenticationError(401), InvalidResponseError("x"), ValueError()]
)
def test_other_errors_are_not_tolerated(error: Exception) -> None:
    assert not isinstance(error, TOLERATED)


def test_a_failed_attempt_is_logged_by_number_and_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waiting = _waiting()

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        waiting.failed(ConnectionFailed("GET http://secret.invalid/version failed"))
        waiting.failed(RequestTimeout("slow"))

    assert [record.getMessage() for record in caplog.records] == [
        "waiting for the clock: attempt 1 failed (ConnectionFailed)",
        "waiting for the clock: attempt 2 failed (RequestTimeout)",
    ]
