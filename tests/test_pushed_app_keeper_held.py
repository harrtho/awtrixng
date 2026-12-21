"""Tests of the held notifications that the pushed app keepers remember."""

import pytest

from awtrixng import NotFoundError, Notification, PushedApp, RepushError
from tests.clients import Connect, resolve
from tests.keeper_clock import (
    NOTIFICATIONS,
    PUSHED,
    Clock,
    Restarting,
    keeper_of,
    refuse,
)

_NAME = "MARKER-NAME-4408"


def _held(name: str = "door", **fields: object) -> Notification:
    return Notification(text="Door", hold=True, name=name, **fields)  # type: ignore[arg-type]


async def test_a_held_notification_is_sent_as_the_client_sends_it(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    await resolve(keeper.send(_held(sound="ding", wakeup=True)))

    assert clock.notified() == [
        {"text": "Door", "hold": True, "name": "door", "sound": "ding", "wakeup": True}
    ]


async def test_a_held_notification_is_sent_again_without_sound_and_wakeup(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(_held(sound="ding", wakeup=True, stack=False)))
    clock.forget()

    result = await resolve(keeper.repush())

    assert result.pushed == 1
    assert clock.notified() == [
        {"text": "Door", "hold": True, "name": "door", "stack": False}
    ]


@pytest.mark.parametrize(
    "notification",
    [
        Notification(text="Door", hold=True),
        Notification(text="Door", name="door"),
        Notification(text="Door", hold=False, name="door"),
        Notification(text="Door"),
        Notification(sound="ding", hold=True, name="door"),
    ],
)
async def test_only_a_named_notification_that_is_held_and_has_something_to_show(
    connect: Connect, notification: Notification
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    await resolve(keeper.send(notification))
    clock.forget()
    result = await resolve(keeper.repush())

    assert result.pushed == 0
    assert clock.requests == []


async def test_a_refused_notification_sends_and_remembers_nothing(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.send(Notification(hold=True, name="door")))
    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.send(PushedApp(text="A")))  # type: ignore[arg-type]

    assert clock.requests == []
    assert (await resolve(keeper.repush())).pushed == 0


@pytest.mark.parametrize("status", [400, 422, 507])
async def test_a_notification_that_the_clock_refused_is_not_remembered(
    connect: Connect, status: int
) -> None:
    clock = Clock({NOTIFICATIONS: refuse(status, "someCode")})
    keeper = keeper_of(connect(clock, max_retries=0))

    with pytest.raises(Exception, match=r"HTTP"):
        await resolve(keeper.send(_held()))
    clock.fail.clear()
    clock.forget()

    assert (await resolve(keeper.repush())).pushed == 0


async def test_two_held_notifications_of_one_name_are_one_entry(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(Notification(text="One", hold=True, name="door")))
    await resolve(keeper.send(Notification(text="Two", hold=True, name="door")))
    clock.forget()

    result = await resolve(keeper.repush())

    assert result.pushed == 1
    assert [body["text"] for body in clock.notified()] == ["Two"]


async def test_dismiss_with_a_name_forgets_the_entry(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(_held("door")))
    await resolve(keeper.send(_held("window")))

    await resolve(keeper.dismiss("door"))

    last = clock.requests[-1]
    assert (last.method, last.url.path) == ("DELETE", f"{NOTIFICATIONS}/door")
    clock.forget()
    await resolve(keeper.repush())
    assert [body["name"] for body in clock.notified()] == ["window"]


async def test_dismiss_forgets_the_entry_also_for_a_404(connect: Connect) -> None:
    clock = Clock({f"{NOTIFICATIONS}/door": refuse(404, "notFound")})
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(_held("door")))

    with pytest.raises(NotFoundError):
        await resolve(keeper.dismiss("door"))
    clock.forget()

    assert (await resolve(keeper.repush())).pushed == 0


async def test_dismiss_that_fails_otherwise_forgets_nothing(connect: Connect) -> None:
    clock = Clock({f"{NOTIFICATIONS}/door": refuse(500, "boom")})
    keeper = keeper_of(connect(clock, max_retries=0))
    await resolve(keeper.send(_held("door")))

    with pytest.raises(Exception, match=r"HTTP 500"):
        await resolve(keeper.dismiss("door"))
    clock.fail.clear()
    clock.forget()

    assert (await resolve(keeper.repush())).pushed == 1


async def test_dismiss_without_a_name_forgets_nothing(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(_held("door")))

    await resolve(keeper.dismiss())

    last = clock.requests[-1]
    assert (last.method, last.url.path) == ("DELETE", f"{NOTIFICATIONS}/active")
    clock.forget()
    assert (await resolve(keeper.repush())).pushed == 1


async def test_dismiss_refuses_a_bad_name_before_sending(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.dismiss("active"))

    assert clock.requests == []


async def test_apps_and_notifications_are_pushed_again_in_one_order(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", PushedApp(text="A")))
    await resolve(keeper.send(_held("door")))
    await resolve(keeper.push("b", PushedApp(text="B")))
    clock.forget()

    await resolve(keeper.repush())

    assert [(r.method, r.url.path) for r in clock.requests] == [
        ("PUT", f"{PUSHED}a"),
        ("POST", NOTIFICATIONS),
        ("PUT", f"{PUSHED}b"),
    ]


async def test_names_and_forget_deal_with_apps_and_clear_with_everything(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("door", PushedApp(text="A")))
    await resolve(keeper.send(_held("door")))

    assert keeper.names() == ("door",)
    keeper.forget("door")
    assert keeper.names() == ()
    clock.forget()
    assert (await resolve(keeper.repush())).pushed == 1
    keeper.clear()
    assert (await resolve(keeper.repush())).pushed == 0


async def test_a_deleted_app_does_not_forget_a_notification_of_its_name(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("door", PushedApp(text="A")))
    await resolve(keeper.send(_held("door")))

    await resolve(keeper.delete("door"))
    clock.forget()

    assert (await resolve(keeper.repush())).pushed == 1
    assert clock.notified()


async def test_a_held_notification_comes_back_after_a_restart(
    connect: Connect,
) -> None:
    clock = Restarting(Restarting.back(), Restarting.gone(), Restarting.back())
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    await resolve(keeper.send(_held(sound="ding")))
    clock.requests.clear()
    clock.log.clear()

    result = await resolve(keeper.reboot(interval=0.1))

    assert result.pushed == 2
    assert clock.notified() == [{"text": "Door", "hold": True, "name": "door"}]
    assert clock.after("GET", "/version")[-1] == ("POST", NOTIFICATIONS)


async def test_the_name_of_a_notification_is_in_no_text(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(_held(_NAME)))
    clock.fail[NOTIFICATIONS] = refuse(422, "validationFailed")

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert _NAME not in str(caught.value)
    assert _NAME not in repr(caught.value)
    assert _NAME not in repr(keeper)
    assert caught.value.result.failed_names == (_NAME,)
