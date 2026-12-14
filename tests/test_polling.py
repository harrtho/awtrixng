"""Tests of the rules for asking a clock again, without any clients."""

import logging
import math

import pytest

from awtrixng import ConnectionFailed, RequestTimeout
from awtrixng._polling import ATTEMPT_TIMEOUT, Polling, check_arguments


def _polling(
    timeout: float = 10.0, interval: float = 1.0, now: float = 100.0
) -> Polling:
    return Polling(
        timeout=timeout,
        interval=interval,
        now=now,
        what="the test run",
        pending="busy",
    )


@pytest.mark.parametrize(
    ("timeout", "interval"), [(30, 1), (0.5, 0.1), (10.0, 20.0), (1, 0.001)]
)
def test_usable_arguments_are_accepted(timeout: float, interval: float) -> None:
    check_arguments(timeout=timeout, interval=interval)


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [True, "1", None, [1]])
def test_an_argument_of_the_wrong_type_raises_type_error(
    name: str, value: object
) -> None:
    arguments: dict[str, object] = {"timeout": 10.0, "interval": 1.0, name: value}

    with pytest.raises(TypeError, match=name):
        check_arguments(**arguments)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf, -math.inf, 1e100])
def test_a_duration_that_cannot_be_used_raises_value_error(
    name: str, value: float
) -> None:
    arguments = {"timeout": 10.0, "interval": 1.0}
    arguments[name] = value

    with pytest.raises(ValueError, match=name):
        check_arguments(**arguments)


def test_the_attempt_timeout_is_the_timeout_of_the_client_if_that_is_shortest() -> None:
    assert _polling().attempt_timeout(2.0, 100.0) == 2.0


def test_the_attempt_timeout_never_exceeds_the_limit_of_an_attempt() -> None:
    assert _polling(timeout=60.0).attempt_timeout(30.0, 100.0) == ATTEMPT_TIMEOUT


def test_the_attempt_timeout_shrinks_to_the_time_left() -> None:
    assert _polling(timeout=10.0).attempt_timeout(30.0, 107.5) == pytest.approx(2.5)


@pytest.mark.parametrize("now", [110.0, 110.1, 500.0])
def test_there_is_no_attempt_timeout_when_time_is_up(now: float) -> None:
    assert _polling(timeout=10.0).attempt_timeout(30.0, now) is None


def test_the_pause_is_the_interval() -> None:
    assert _polling(interval=1.5).pause(100.0) == 1.5


def test_the_pause_is_given_while_time_is_left_after_it() -> None:
    assert _polling(timeout=10.0, interval=4.0).pause(105.0) == 4.0


@pytest.mark.parametrize("now", [106.0, 108.0, 110.0, 111.0])
def test_there_is_no_pause_when_time_is_up_before_it_ends(now: float) -> None:
    assert _polling(timeout=10.0, interval=4.0).pause(now) is None


def test_the_expired_error_is_a_request_timeout_that_names_the_time() -> None:
    error = _polling(timeout=30.0).expired()

    assert isinstance(error, RequestTimeout)
    assert str(error) == "the test run did not finish within 30 seconds"
    assert error.__cause__ is None


def test_the_expired_error_says_that_the_clock_kept_working() -> None:
    polling = _polling()
    polling.still_working()

    assert str(polling.expired()).endswith(
        ": the clock kept answering that it was busy"
    )


def test_the_expired_error_has_the_last_error_as_its_cause() -> None:
    polling = _polling()
    first = ConnectionFailed("first")
    last = RequestTimeout("last")
    polling.failed(first)
    polling.failed(last)

    error = polling.expired()

    assert error.__cause__ is last
    assert "kept answering" not in str(error)


def test_a_working_answer_after_an_error_clears_the_cause() -> None:
    polling = _polling()
    polling.failed(ConnectionFailed("failed"))
    polling.still_working()

    error = polling.expired()

    assert "kept answering" in str(error)
    assert error.__cause__ is None


def test_an_error_after_a_working_answer_removes_the_remark() -> None:
    polling = _polling()
    polling.still_working()
    polling.failed(ConnectionFailed("failed"))

    assert "kept answering" not in str(polling.expired())


def test_the_log_names_the_kind_of_error_and_nothing_else(
    caplog: pytest.LogCaptureFixture,
) -> None:
    polling = _polling()

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        polling.failed(ConnectionFailed("SECRET-TEXT"))
        polling.still_working()

    assert "ConnectionFailed" in caplog.text
    assert "SECRET-TEXT" not in caplog.text
