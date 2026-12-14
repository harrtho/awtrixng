"""Tests of the rules for following the log, without any clients."""

import logging
import math
import random

import pytest

from awtrixng import ConnectionFailed, RequestTimeout
from awtrixng._following import (
    ATTEMPT_TIMEOUT,
    OVERLAP,
    LogFollower,
    Outage,
    check_arguments,
)
from tests.logs_device import FakeLog

# Arguments.


@pytest.mark.parametrize(
    ("interval", "reconnect_timeout", "history"),
    [(1, 120, True), (0.01, None, False), (3600.0, 0.5, True)],
)
def test_usable_arguments_are_accepted(
    interval: float, reconnect_timeout: float | None, history: bool
) -> None:
    check_arguments(
        interval=interval, reconnect_timeout=reconnect_timeout, history=history
    )


@pytest.mark.parametrize("name", ["interval", "reconnect_timeout"])
@pytest.mark.parametrize("value", [True, "1", [1], b"1"])
def test_a_duration_of_the_wrong_type_raises_type_error(
    name: str, value: object
) -> None:
    arguments: dict[str, object] = {
        "interval": 1.0,
        "reconnect_timeout": 1.0,
        "history": True,
        name: value,
    }

    with pytest.raises(TypeError, match=name):
        check_arguments(**arguments)  # type: ignore[arg-type]


def test_an_interval_that_is_none_raises_type_error() -> None:
    with pytest.raises(TypeError, match="interval"):
        check_arguments(
            interval=None,  # type: ignore[arg-type]
            reconnect_timeout=1.0,
            history=True,
        )


@pytest.mark.parametrize("name", ["interval", "reconnect_timeout"])
@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf, -math.inf, 1e100])
def test_a_duration_that_cannot_be_used_raises_value_error(
    name: str, value: float
) -> None:
    arguments: dict[str, object] = {
        "interval": 1.0,
        "reconnect_timeout": 1.0,
        "history": True,
        name: value,
    }

    with pytest.raises(ValueError, match=name):
        check_arguments(**arguments)  # type: ignore[arg-type]


@pytest.mark.parametrize("history", [1, 0, "yes", None])
def test_a_history_that_is_no_bool_raises_type_error(history: object) -> None:
    with pytest.raises(TypeError, match="history"):
        check_arguments(
            interval=1.0,
            reconnect_timeout=1.0,
            history=history,  # type: ignore[arg-type]
        )


# The follower.


def _poll(follower: LogFollower, log: FakeLog) -> list[str]:
    """Ask the log as the clients do, and follow a refetch at once."""
    emitted: list[str] = []
    while True:
        emitted += follower.accept(*log.answer(follower.after))
        if not follower.resyncing:
            return emitted


def test_the_first_poll_gives_the_history() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(5)

    assert _poll(follower, log) == [f"line {n}" for n in range(1, 6)]


def test_the_first_poll_without_history_gives_nothing() -> None:
    log, follower = FakeLog(), LogFollower(history=False)
    log.extend(5)

    assert _poll(follower, log) == []
    assert follower.after == 0


def test_lines_after_a_first_poll_without_history_are_given_once() -> None:
    log, follower = FakeLog(), LogFollower(history=False)
    log.extend(5)
    _poll(follower, log)
    log.extend(2)

    assert _poll(follower, log) == ["line 6", "line 7"]
    assert _poll(follower, log) == []


def test_an_empty_log_gives_nothing_and_asks_from_the_start() -> None:
    log, follower = FakeLog(), LogFollower(history=True)

    assert _poll(follower, log) == []
    assert _poll(follower, log) == []
    assert follower.after == 0


@pytest.mark.parametrize("history", [True, False])
def test_the_first_lines_of_a_log_that_was_empty_are_given(history: bool) -> None:
    log, follower = FakeLog(), LogFollower(history=history)
    _poll(follower, log)
    log.extend(3)

    assert _poll(follower, log) == ["line 1", "line 2", "line 3"]


def test_an_unchanged_log_gives_nothing() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)

    assert _poll(follower, log) == []
    assert _poll(follower, log) == []


def test_the_request_asks_for_the_overlap_with_what_was_seen() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)

    assert follower.after == 20 - OVERLAP


def test_few_lines_ask_from_the_start() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(3)
    _poll(follower, log)

    assert follower.after == 0


def test_new_lines_are_given_in_order_and_once() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(10)
    _poll(follower, log)
    log.extend(3)

    assert _poll(follower, log) == ["line 11", "line 12", "line 13"]
    assert _poll(follower, log) == []


def test_identical_lines_are_not_taken_for_one() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    for _ in range(3):
        log.append("same")
    assert _poll(follower, log) == ["same"] * 3
    for _ in range(4):
        log.append("same")

    assert _poll(follower, log) == ["same"] * 4
    assert _poll(follower, log) == []


def test_a_restart_to_lower_numbers_gives_the_new_lines() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)
    log.restart()
    log.append("boot a")
    log.append("boot b")

    assert _poll(follower, log) == ["boot a", "boot b"]
    assert follower.after == 0


def test_a_restart_to_lower_numbers_gives_the_new_lines_without_history() -> None:
    log, follower = FakeLog(), LogFollower(history=False)
    log.extend(20)
    _poll(follower, log)
    log.restart()
    log.append("boot a")

    assert _poll(follower, log) == ["boot a"]


def test_a_restart_to_higher_numbers_gives_all_new_lines() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(5)
    _poll(follower, log)
    log.restart()
    for index in range(12):
        log.append(f"boot {index}")

    assert _poll(follower, log) == [f"boot {index}" for index in range(12)]


def test_a_restart_with_the_same_numbers_gives_all_new_lines() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)
    log.restart()
    for index in range(20):
        log.append(f"boot {index}")

    assert _poll(follower, log) == [f"boot {index}" for index in range(20)]


def test_a_restart_to_an_empty_log_gives_nothing_and_goes_on() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)
    log.restart()

    assert _poll(follower, log) == []
    assert follower.after == 0
    log.append("boot")
    assert _poll(follower, log) == ["boot"]


def test_a_refetch_needs_no_pause() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(20)
    _poll(follower, log)
    log.restart()
    log.append("boot")

    assert follower.accept(*log.answer(follower.after)) == []
    assert follower.resyncing
    assert follower.after == 0


def test_lines_lost_between_two_polls_are_not_invented() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(10)
    _poll(follower, log)
    log.extend(100)

    emitted = _poll(follower, log)

    assert emitted == [f"line {n}" for n in range(77, 111)]
    assert len(emitted) == log.capacity


def test_a_page_that_still_overlaps_a_little_gives_no_line_twice() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(40)
    _poll(follower, log)
    log.extend(30)

    emitted = _poll(follower, log)

    assert emitted == [f"line {n}" for n in range(41, 71)]


def test_a_huge_page_is_given_completely_and_asks_for_a_valid_number() -> None:
    log, follower = FakeLog(capacity=5000), LogFollower(history=True)
    log.extend(5000)

    assert len(_poll(follower, log)) == 5000
    assert 0 <= follower.after <= 2**32 - 1


def test_numbers_that_wrap_around_are_a_restart() -> None:
    follower = LogFollower(history=True)
    follower.accept(2**32 - 1, ["a", "b"])

    assert follower.accept(1, ["c"]) == []
    assert follower.resyncing
    assert follower.accept(1, ["c"]) == ["c"]


def test_a_page_without_lines_for_a_log_that_was_seen_is_a_restart() -> None:
    follower = LogFollower(history=True)
    follower.accept(5, ["a", "b", "c", "d", "e"])

    assert follower.accept(5, []) == []
    assert follower.resyncing


def test_a_first_page_with_a_number_and_no_lines_gives_what_comes_after() -> None:
    # The clock does not do this, as the newest line is always in its ring. The
    # follower takes the number as the newest line that it has seen.
    follower = LogFollower(history=True)

    assert follower.accept(5, []) == []
    assert follower.after == 5
    assert follower.accept(7, ["a", "b"]) == ["a", "b"]
    assert follower.after == 5


def test_the_state_is_kept_if_the_lines_are_not_all_read() -> None:
    log, follower = FakeLog(), LogFollower(history=True)
    log.extend(10)
    _poll(follower, log)
    log.extend(3)
    lines = iter(follower.accept(*log.answer(follower.after)))
    next(lines)
    del lines

    assert _poll(follower, log) == []


def _run_random(seed: int, history: bool) -> None:
    rng = random.Random(seed)
    log, follower = FakeLog(), LogFollower(history=history)
    # The number of the newest line that the follower must have seen.
    base = 0
    started = False
    boot = 0
    for _ in range(300):
        if rng.random() < 0.1:
            log.restart()
            boot += 1
            base = 0
        # Up to more than the ring holds, so that lines are lost. After a restart
        # the new lines can come before the next poll.
        for _ in range(rng.choice([0, 0, 1, 2, 5, 12, 30, 40, 100])):
            log.append(f"boot {boot} number {log.newest + 1}")
        got = _poll(follower, log)
        if not started and not history:
            expected: list[str] = []
        else:
            fresh = log.newest - base
            expected = log.lines[max(0, len(log.lines) - fresh) :] if fresh > 0 else []
        started = True
        # What the ring still holds of the new lines, each of them once.
        assert got == expected
        base = log.newest


@pytest.mark.parametrize("history", [True, False])
@pytest.mark.parametrize("seed", range(60))
def test_random_appends_restarts_and_rotations(seed: int, history: bool) -> None:
    _run_random(seed, history)


# The outage.


def _outage(timeout: float | None = 60.0) -> Outage:
    return Outage(timeout)


def test_the_attempt_timeout_is_the_timeout_of_the_client_if_that_is_shortest() -> None:
    assert _outage().attempt_timeout(2.0, 100.0) == 2.0


def test_the_attempt_timeout_never_exceeds_the_limit_of_an_attempt() -> None:
    assert _outage().attempt_timeout(30.0, 100.0) == ATTEMPT_TIMEOUT


def test_the_attempt_timeout_is_the_time_left_in_an_outage() -> None:
    outage = _outage(3.0)
    outage.failed(ConnectionFailed("x"), 100.0)

    assert outage.attempt_timeout(10.0, 101.0) == 2.0


def test_the_attempt_timeout_is_none_when_the_outage_is_over() -> None:
    outage = _outage(3.0)
    outage.failed(ConnectionFailed("x"), 100.0)

    assert outage.attempt_timeout(10.0, 103.0) is None
    assert outage.attempt_timeout(10.0, 200.0) is None


def test_the_deadline_starts_with_the_first_failure_of_a_series() -> None:
    outage = _outage(10.0)
    outage.failed(ConnectionFailed("x"), 100.0)
    outage.failed(ConnectionFailed("y"), 108.0)

    assert outage.attempt_timeout(10.0, 109.0) == 1.0


def test_an_answer_ends_the_outage_and_the_next_one_starts_again() -> None:
    outage = _outage(10.0)
    outage.failed(ConnectionFailed("x"), 100.0)
    outage.answered()

    assert outage.attempt_timeout(10.0, 500.0) == ATTEMPT_TIMEOUT
    outage.failed(ConnectionFailed("x"), 500.0)
    assert outage.attempt_timeout(10.0, 505.0) == 5.0


def test_without_a_limit_the_outage_never_ends() -> None:
    outage = _outage(None)
    outage.failed(ConnectionFailed("x"), 100.0)

    assert outage.attempt_timeout(10.0, 1e9) == ATTEMPT_TIMEOUT
    assert outage.pause(1.0, 1e9) == 1.0


def test_the_pause_is_the_interval() -> None:
    assert _outage().pause(1.0, 100.0) == 1.0


def test_the_pause_is_none_if_it_would_end_after_the_deadline() -> None:
    outage = _outage(5.0)
    outage.failed(ConnectionFailed("x"), 100.0)

    assert outage.pause(1.0, 101.0) == 1.0
    assert outage.pause(4.0, 101.0) is None
    assert outage.pause(9.0, 101.0) is None


def test_the_expired_outage_has_the_last_error_as_its_cause() -> None:
    outage = _outage(5.0)
    error = ConnectionFailed("x")
    outage.failed(RequestTimeout("earlier"), 100.0)
    outage.failed(error, 101.0)

    expired = outage.expired()

    assert isinstance(expired, RequestTimeout)
    assert expired.__cause__ is error
    assert str(expired) == "the clock could not be reached for 5 seconds"


def test_a_failure_is_logged_without_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    outage = _outage()

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        outage.failed(ConnectionFailed("secret-marker"), 100.0)

    assert "ConnectionFailed" in caplog.text
    assert "secret-marker" not in caplog.text
