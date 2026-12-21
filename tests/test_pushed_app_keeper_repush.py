"""Tests of the failures of a push again of remembered apps, on both clients."""

import pickle

import httpx
import pytest

from awtrixng import (
    AuthenticationError,
    AwtrixError,
    ConnectionFailed,
    ForbiddenError,
    PushedApp,
    RepushError,
    RepushResult,
    RequestTimeout,
)
from tests.clients import Connect, resolve
from tests.keeper_clock import (
    PUSHED,
    Clock,
    Keeper,
    keeper_of,
    lose_the_connection,
    refuse,
)

_NAME = "MARKER-NAME-4408"
_TEXT = "MARKER-TEXT-9921"


async def _filled(keeper: Keeper, *names: str) -> None:
    for name in names:
        await resolve(keeper.push(name, PushedApp(text=_TEXT)))


async def test_a_refused_entry_is_counted_and_the_others_go_on(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await _filled(keeper, "a", "b", "c")
    clock.forget()
    clock.fail[f"{PUSHED}b"] = refuse(422, "validationFailed")

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert clock.pushed_names() == ["a", "b", "c"]
    result = caught.value.result
    assert (result.pushed, result.failed, result.aborted) == (2, 1, False)
    assert result.unsent == 0
    assert result.failed_names == ("b",)
    assert caught.value.__cause__ is None
    assert keeper.names() == ("a", "b", "c")


@pytest.mark.parametrize(
    ("status", "code"), [(400, "bad"), (404, "gone"), (507, "full"), (503, "other")]
)
async def test_any_other_error_answer_is_counted_too(
    connect: Connect, status: int, code: str
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock, max_retries=0))
    await _filled(keeper, "a", "b")
    clock.fail[f"{PUSHED}a"] = refuse(status, code)

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert (caught.value.result.pushed, caught.value.result.failed) == (1, 1)
    assert caught.value.result.aborted is False


@pytest.mark.parametrize(
    ("answer", "cause"),
    [
        (lose_the_connection, ConnectionFailed),
        (refuse(401, "unauthorized"), AuthenticationError),
        (refuse(403, "forbidden"), ForbiddenError),
    ],
)
async def test_a_lost_connection_and_a_refused_login_stop_the_push_again(
    connect: Connect, answer: object, cause: type[Exception]
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock, max_retries=0))
    await _filled(keeper, "a", "b", "c")
    clock.forget()
    clock.fail[f"{PUSHED}b"] = answer  # type: ignore[assignment]

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert clock.pushed_names() == ["a", "b"]
    result = caught.value.result
    assert (result.pushed, result.failed, result.aborted) == (1, 0, True)
    # The entry that was stopped and the one after it were not sent.
    assert result.unsent == 2
    assert "2 remembered" in str(caught.value)
    assert type(caught.value.__cause__) is cause
    assert keeper.names() == ("a", "b", "c")


async def test_a_timeout_stops_the_push_again(connect: Connect) -> None:
    def time_out(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    clock = Clock()
    keeper = keeper_of(connect(clock, max_retries=0))
    await _filled(keeper, "a", "b")
    clock.fail[f"{PUSHED}a"] = time_out

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert (caught.value.result.pushed, caught.value.result.aborted) == (0, True)
    assert caught.value.result.unsent == 2
    assert type(caught.value.__cause__) is RequestTimeout


async def test_the_failure_of_a_push_again_can_be_repeated(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await _filled(keeper, "a", "b")
    clock.fail[f"{PUSHED}b"] = refuse(422, "validationFailed")
    with pytest.raises(RepushError):
        await resolve(keeper.repush())
    clock.fail.clear()
    clock.forget()

    result = await resolve(keeper.repush())

    assert result.pushed == 2
    assert clock.pushed_names() == ["a", "b"]


async def test_no_name_or_content_is_in_a_text_of_the_result_or_the_error(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push(_NAME, PushedApp(text=_TEXT)))
    clock.fail[f"{PUSHED}{_NAME}"] = refuse(422, "validationFailed")

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    texts = [
        repr(keeper),
        repr(caught.value.result),
        str(caught.value),
        repr(caught.value),
    ]
    for text in texts:
        assert _NAME not in text
        assert _TEXT not in text
    assert caught.value.result.failed_names == (_NAME,)


def test_the_result_shows_counts_only() -> None:
    result = RepushResult(pushed=2, failed=1, aborted=True, failed_names=("x",))

    assert (
        repr(result)
        == "RepushResult(pushed=2, failed=1, expired=0, skipped=0, unsent=0, aborted=True)"
    )


def test_the_text_of_the_error_holds_numbers_only() -> None:
    failed = RepushError(RepushResult(pushed=1, failed=2, failed_names=("a", "b")))
    stopped = RepushError(RepushResult(pushed=1, failed=1, unsent=2, aborted=True))
    only_stopped = RepushError(RepushResult(pushed=1, unsent=1, aborted=True))

    assert str(failed) == "2 remembered entries were not pushed again"
    assert str(stopped) == (
        "the push again of the remembered apps was stopped, "
        "and 3 remembered entries were not pushed again"
    )
    # A stop never says that nothing was left out.
    assert str(only_stopped).endswith("and 1 remembered entries were not pushed again")


def test_the_error_is_an_awtrix_error_that_survives_a_pickle() -> None:
    error = RepushError(RepushResult(pushed=1, failed=1, failed_names=("a",)))

    again: RepushError = pickle.loads(pickle.dumps(error))

    assert isinstance(again, AwtrixError)
    assert again.result == error.result


async def test_the_cause_of_a_stop_and_the_debug_log_carry_the_request_path(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock, max_retries=0))

    with caplog.at_level("DEBUG", logger="awtrixng"):
        await resolve(keeper.push(_NAME, PushedApp(text=_TEXT)))
        clock.fail[f"{PUSHED}{_NAME}"] = lose_the_connection
        with pytest.raises(RepushError) as caught:
            await resolve(keeper.repush())

    # What the keeper writes holds no name, what it chains and the client logs does.
    assert _NAME not in str(caught.value)
    assert _NAME not in repr(caught.value.result)
    assert _NAME in str(caught.value.__cause__)
    assert any(_NAME in record.getMessage() for record in caplog.records)
    assert not any(_TEXT in record.getMessage() for record in caplog.records)
    assert not any(
        record.name == "awtrixng.pushed_app_keeper" for record in caplog.records
    )
