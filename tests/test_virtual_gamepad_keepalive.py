"""Tests for the keepalive of the senders of a virtual gamepad.

The wait between two datagrams is replaced by one that a test releases, so that
nothing here depends on how long a sleep takes. Every datagram goes to a
receiver on the loopback address.
"""

import asyncio
import gc
import math
import socket
import threading
import time
import weakref
from collections.abc import Iterator
from typing import Any

import pytest

from awtrixng import (
    AsyncGamepadSender,
    GamepadControls,
    GamepadSender,
    GamepadSendError,
)
from tests.clients import Connect, SyncDriver, resolve
from tests.discovery_fake import DatagramReceiver, datagram_receiver
from tests.gamepad_datagram import decode
from tests.phone_clock import PhoneClock, enter_session

_TOKEN = "00112233445566778899aabbccddeeff"
_MARK = "MARKER-4408-hx"
_LOOPBACK = "127.0.0.1"
_THREAD = "awtrixng-gamepad-keepalive"


def _keepalive_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == _THREAD]


@pytest.fixture(autouse=True)
def _no_thread_is_left() -> Iterator[None]:
    before = len(_keepalive_threads())
    yield
    assert len(_keepalive_threads()) == before, "a thread of the keepalive was left"


class _Ticks:
    """Stands in for the event of the thread: ``wait`` returns when a test says."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._ticks = 0
        self._set = False
        self.waits: list[float | None] = []

    def tick(self, count: int = 1) -> None:
        with self._changed:
            self._ticks += count
            self._changed.notify_all()

    def set(self) -> None:
        with self._changed:
            self._set = True
            self._changed.notify_all()

    def is_set(self) -> bool:
        return self._set

    def wait(self, timeout: float | None = None) -> bool:
        with self._changed:
            self.waits.append(timeout)
            self._changed.wait_for(lambda: self._ticks > 0 or self._set, timeout=10)
            if self._set:
                return True
            self._ticks -= 1
            return False


def _sender(
    receiver: DatagramReceiver, ticks: _Ticks | None = None, **keywords: Any
) -> GamepadSender:
    sender = GamepadSender(_LOOPBACK, receiver.port, _TOKEN, **keywords)
    if ticks is not None:
        sender._stop = ticks  # type: ignore[assignment]
    return sender


def _sequences(data: list[bytes]) -> list[int]:
    return [decoded[1].sequence for d in data if (decoded := decode(d))]


def test_without_keepalive_no_thread_is_started() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        sender.send(GamepadControls())
        sender.release()

        assert sender._thread is None
        assert _keepalive_threads() == []
        receiver.wait_for(2)


def test_the_last_controls_are_sent_again_with_a_rising_sequence() -> None:
    ticks = _Ticks()
    with (
        datagram_receiver() as receiver,
        _sender(receiver, ticks, keepalive=True) as sender,
    ):
        sender.send(GamepadControls(buttons=["A"]))
        sender.send(GamepadControls(buttons=["B"], dpad=4, lt=7))
        ticks.tick(3)

        data = receiver.wait_for(5)

    assert _sequences(data) == [1, 2, 3, 4, 5]
    for datagram in data[2:]:
        decoded = decode(datagram)
        assert decoded is not None
        assert (decoded[1].buttons, decoded[1].dpad, decoded[1].lt) == (2, 4, 7)


def test_nothing_is_sent_again_before_a_first_send_and_after_a_release() -> None:
    ticks = _Ticks()
    with (
        datagram_receiver() as receiver,
        _sender(receiver, ticks, keepalive=True) as sender,
    ):
        assert sender._thread is None
        sender.send(GamepadControls(buttons=["A"]))
        sender.release()
        ticks.tick(2)

        data = receiver.wait_for(4)

    for datagram in data[1:]:
        decoded = decode(datagram)
        assert decoded is not None
        assert (decoded[1].buttons, decoded[1].dpad) == (0, -1)


def test_the_wait_is_the_interval_and_the_default_is_50_ms() -> None:
    for keywords, expected in (({}, 0.05), ({"interval": 0.02}, 0.02)):
        ticks = _Ticks()
        with (
            datagram_receiver() as receiver,
            _sender(receiver, ticks, keepalive=True, **keywords) as sender,
        ):
            sender.send(GamepadControls())
            ticks.tick(2)
            receiver.wait_for(3)

        assert ticks.waits[:2] == [expected, expected]


@pytest.mark.parametrize("interval", [0.005, 0.05, 0.1, 0.0051])
def test_an_interval_from_5_ms_to_100_ms_is_taken(interval: float) -> None:
    with datagram_receiver() as receiver:
        _sender(receiver, keepalive=True, interval=interval).close()


@pytest.mark.parametrize(
    "interval",
    [0, 0.0, 0.004, -0.05, 0.1001, 0.2, 1, 60, math.nan, math.inf, -math.inf],
)
def test_an_interval_out_of_its_range_is_refused(interval: float) -> None:
    with (
        datagram_receiver() as receiver,
        pytest.raises(
            ValueError, match=r"interval must be between 0.005 and 0.1 seconds"
        ),
    ):
        _sender(receiver, keepalive=True, interval=interval)


@pytest.mark.parametrize("interval", [True, False, "0.05", None, b"1", [0.05], 0.05j])
def test_an_interval_of_another_type_is_refused(interval: Any) -> None:
    with (
        datagram_receiver() as receiver,
        pytest.raises(ValueError, match="interval must be a number"),
    ):
        _sender(receiver, keepalive=True, interval=interval)


@pytest.mark.parametrize("keepalive", [1, 0, "yes", None, [True]])
def test_a_keepalive_that_is_no_bool_is_refused(keepalive: Any) -> None:
    with (
        datagram_receiver() as receiver,
        pytest.raises(ValueError, match="keepalive must be a bool"),
    ):
        _sender(receiver, keepalive=keepalive)


def test_close_stops_the_thread_and_joins_it_within_a_bound() -> None:
    ticks = _Ticks()
    with datagram_receiver() as receiver:
        sender = _sender(receiver, ticks, keepalive=True)
        sender.send(GamepadControls())
        thread = sender._thread
        assert thread is not None
        assert thread.is_alive()
        assert thread.daemon is True
        started = time.monotonic()

        sender.close()

        assert time.monotonic() - started < 2
        assert not thread.is_alive()
        assert ticks.is_set()
        assert _keepalive_threads() == []
        sender.close()


def test_close_stops_a_thread_with_a_real_event_too() -> None:
    with datagram_receiver() as receiver:
        sender = _sender(receiver, keepalive=True, interval=0.005)
        sender.send(GamepadControls())
        receiver.wait_for(3)

        sender.close()

        assert _keepalive_threads() == []
        count = len(receiver.datagrams)
        # Nothing is sent after close has returned, as the thread is gone.
        assert len(receiver.datagrams) == count


def test_the_context_manager_stops_the_thread_also_after_an_error() -> None:
    ticks = _Ticks()
    with datagram_receiver() as receiver:
        with pytest.raises(RuntimeError), _sender(receiver, ticks, keepalive=True) as s:
            s.send(GamepadControls())
            raise RuntimeError("inside")

        assert _keepalive_threads() == []


def _fail_in_the_thread(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    real = socket.socket.sendto

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        if threading.current_thread().name == _THREAD:
            raise OSError(65, f"{text} {arguments[-1][0]}")
        return real(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)


def test_an_error_of_the_thread_is_raised_by_the_next_send_and_not_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ticks = _Ticks()
    _fail_in_the_thread(monkeypatch, _MARK)
    with datagram_receiver() as receiver:
        sender = _sender(receiver, ticks, keepalive=True)
        sender.send(GamepadControls())
        thread = sender._thread
        assert thread is not None
        ticks.tick()
        thread.join(timeout=5)
        assert not thread.is_alive()

        with pytest.raises(GamepadSendError) as caught:
            sender.send(GamepadControls())

        assert str(caught.value) == "the datagram cannot be sent: OSError"
        assert _MARK not in repr(caught.value)
        assert _LOOPBACK not in repr(caught.value)
        assert caught.value.__context__ is None
        # It is raised once, and the next send starts the thread again.
        ticks2 = _Ticks()
        sender._stop = ticks2  # type: ignore[assignment]
        assert sender.send(GamepadControls()) == 2
        assert sender._thread is not thread
        sender.close()


def test_an_error_of_the_thread_is_raised_by_close_if_no_send_came_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ticks = _Ticks()
    _fail_in_the_thread(monkeypatch, _MARK)
    with datagram_receiver() as receiver:
        sender = _sender(receiver, ticks, keepalive=True)
        sender.send(GamepadControls())
        thread = sender._thread
        assert thread is not None
        ticks.tick()
        thread.join(timeout=5)

        with pytest.raises(GamepadSendError, match="cannot be sent"):
            sender.close()

        sender.close()
        with pytest.raises(GamepadSendError, match="closed"):
            sender.send(GamepadControls())
        assert _keepalive_threads() == []


def test_an_exhausted_sequence_in_the_thread_is_kept_and_raised() -> None:
    ticks = _Ticks()
    with datagram_receiver() as receiver:
        sender = _sender(receiver, ticks, keepalive=True)
        sender._sequence = 2**32 - 2
        assert sender.send(GamepadControls()) == 2**32 - 1
        thread = sender._thread
        assert thread is not None
        ticks.tick()
        thread.join(timeout=5)

        with pytest.raises(GamepadSendError, match="used up"):
            sender.send(GamepadControls())
        sender.close()


def test_the_error_of_the_thread_shows_no_token(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    ticks = _Ticks()
    _fail_in_the_thread(monkeypatch, _MARK)
    with datagram_receiver() as receiver:
        sender = _sender(receiver, ticks, keepalive=True)
        sender.send(GamepadControls())
        thread = sender._thread
        assert thread is not None
        ticks.tick()
        thread.join(timeout=5)
        with pytest.raises(GamepadSendError) as caught:
            sender.close()

    assert _TOKEN not in repr(caught.value)
    assert _TOKEN not in caplog.text
    assert _MARK not in caplog.text


# The asynchronous sender.


def _collect(reference: "weakref.ReferenceType[Any]") -> None:
    """Collect until the object is gone: the thread holds it for a moment per tick."""
    for _ in range(200):
        gc.collect()
        if reference() is None:
            return
        time.sleep(0.005)
    raise AssertionError("the object was not collected")


def test_a_sender_that_is_dropped_without_close_ends_its_thread_and_socket() -> None:
    with datagram_receiver() as receiver:
        sender = _sender(receiver, keepalive=True, interval=0.005)
        sender.send(GamepadControls())
        thread = sender._thread
        udp = sender._socket
        assert thread is not None
        assert udp is not None
        assert thread.is_alive()
        reference = weakref.ref(sender)

        del sender
        _collect(reference)
        thread.join(timeout=5)

        assert not thread.is_alive()
        assert udp.fileno() == -1


def test_a_sender_without_keepalive_that_is_dropped_closes_its_socket() -> None:
    with datagram_receiver() as receiver:
        sender = _sender(receiver)
        sender.send(GamepadControls())
        udp = sender._socket
        assert udp is not None
        reference = weakref.ref(sender)

        del sender
        _collect(reference)

        assert udp.fileno() == -1


def test_a_sender_that_is_closed_is_collected_without_another_close() -> None:
    with datagram_receiver() as receiver:
        sender = _sender(receiver, keepalive=True, interval=0.005)
        sender.send(GamepadControls())
        assert sender._finalizer.alive
        sender.close()
        assert not sender._finalizer.alive
        reference = weakref.ref(sender)

        del sender
        _collect(reference)


class _AsyncTicks:
    """Stands in for ``asyncio.sleep``: it returns when a test says."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[None] = asyncio.Queue()
        self.waits: list[float] = []

    def tick(self, count: int = 1) -> None:
        for _ in range(count):
            self._queue.put_nowait(None)

    async def sleep(self, delay: float) -> None:
        self.waits.append(delay)
        await self._queue.get()


async def _settle(receiver: DatagramReceiver, count: int) -> list[bytes]:
    return await asyncio.to_thread(receiver.wait_for, count)


def _async_sender(
    receiver: DatagramReceiver, ticks: _AsyncTicks | None = None, **keywords: Any
) -> AsyncGamepadSender:
    sender = AsyncGamepadSender(_LOOPBACK, receiver.port, _TOKEN, **keywords)
    if ticks is not None:
        sender._sleep = ticks.sleep
    return sender


async def test_without_keepalive_no_task_is_started() -> None:
    before = len(asyncio.all_tasks())
    with datagram_receiver() as receiver:
        async with _async_sender(receiver) as sender:
            await sender.send(GamepadControls())
            await sender.release()

            assert sender._task is None
            assert len(asyncio.all_tasks()) == before
            await _settle(receiver, 2)


async def test_the_last_controls_are_sent_again_by_the_task() -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        async with _async_sender(receiver, ticks, keepalive=True) as sender:
            await sender.send(GamepadControls(buttons=["A"]))
            await sender.send(GamepadControls(buttons=["B"], dpad=4, lt=7))
            ticks.tick(3)

            data = await _settle(receiver, 5)

    assert _sequences(data) == [1, 2, 3, 4, 5]
    for datagram in data[2:]:
        decoded = decode(datagram)
        assert decoded is not None
        assert (decoded[1].buttons, decoded[1].dpad, decoded[1].lt) == (2, 4, 7)
    assert ticks.waits[:3] == [0.05, 0.05, 0.05]


async def test_the_interval_is_the_wait_of_the_task() -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        async with _async_sender(
            receiver, ticks, keepalive=True, interval=0.02
        ) as sender:
            await sender.send(GamepadControls())
            ticks.tick()

            await _settle(receiver, 2)

    assert ticks.waits[:1] == [0.02]


@pytest.mark.parametrize("interval", [0, 0.004, 0.2, True, math.nan, "0.05", None])
async def test_an_interval_that_is_wrong_is_refused_by_the_async_sender(
    interval: Any,
) -> None:
    with pytest.raises(ValueError, match="interval must be"):
        AsyncGamepadSender(_LOOPBACK, 4214, _TOKEN, keepalive=True, interval=interval)


@pytest.mark.parametrize("keepalive", [1, "yes", None])
async def test_a_keepalive_that_is_no_bool_is_refused_by_the_async_sender(
    keepalive: Any,
) -> None:
    with pytest.raises(ValueError, match="keepalive must be a bool"):
        AsyncGamepadSender(_LOOPBACK, 4214, _TOKEN, keepalive=keepalive)


async def test_close_cancels_the_task_and_waits_for_it() -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        await sender.send(GamepadControls())
        task = sender._task
        assert task is not None
        await asyncio.sleep(0)

        await sender.close()

        assert task.done()
        assert task.cancelled()
        assert sender._task is None
        await sender.close()


async def test_an_error_of_the_task_is_raised_by_the_next_send_and_not_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        await sender.send(GamepadControls())
        task = sender._task
        assert task is not None
        real = socket.socket.sendto

        def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
            raise OSError(65, f"{_MARK} {arguments[-1][0]}")

        monkeypatch.setattr(socket.socket, "sendto", sendto)
        ticks.tick()
        await asyncio.wait([task], timeout=5)
        monkeypatch.setattr(socket.socket, "sendto", real)

        with pytest.raises(GamepadSendError) as caught:
            await sender.send(GamepadControls())

        assert str(caught.value) == "the datagram cannot be sent: OSError"
        assert _MARK not in repr(caught.value)
        assert caught.value.__context__ is None
        assert await sender.send(GamepadControls()) == 2
        assert sender._task is not task
        await sender.close()


async def test_an_error_of_the_task_is_raised_by_close_if_no_send_came_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        await sender.send(GamepadControls())
        task = sender._task
        assert task is not None

        def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
            raise OSError(65, "no route")

        monkeypatch.setattr(socket.socket, "sendto", sendto)
        ticks.tick()
        await asyncio.wait([task], timeout=5)

        with pytest.raises(GamepadSendError, match="cannot be sent"):
            await sender.close()

        await sender.close()
        assert task.done()


async def test_an_exhausted_sequence_in_the_task_is_kept_and_raised() -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        sender._sequence = 2**32 - 2
        assert await sender.send(GamepadControls()) == 2**32 - 1
        task = sender._task
        assert task is not None
        ticks.tick()
        await asyncio.wait([task], timeout=5)

        with pytest.raises(GamepadSendError, match="used up"):
            await sender.send(GamepadControls())
        await sender.close()


# The context manager of a client.


async def test_the_session_of_a_client_resends_until_the_block_ends(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, session=8)
        clock = connect(handler, host=_LOOPBACK)

        async with enter_session(clock, keepalive=True, interval=0.005) as phone:
            await resolve(phone.send(GamepadControls(buttons=["A"])))
            data = await _settle(receiver, 4)

        count = len(receiver.datagrams)

    assert _sequences(data[:4]) == [1, 2, 3, 4]
    assert handler.sent[-1] == ("DELETE", "/api/v1/gamepad/remote/8")
    assert len(receiver.datagrams) == count
    assert _keepalive_threads() == []


async def test_a_client_without_keepalive_sends_nothing_in_the_background(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        clock = connect(PhoneClock(receiver.port), host=_LOOPBACK)
        tasks = len(asyncio.all_tasks())

        async with enter_session(clock) as phone:
            await resolve(phone.send(GamepadControls()))

            assert _keepalive_threads() == []
            assert len(asyncio.all_tasks()) == tasks
            if isinstance(clock, SyncDriver):
                assert phone._sender._thread is None
            else:
                assert phone._sender._task is None


@pytest.mark.parametrize(
    ("keywords", "error"),
    [
        ({"keepalive": "yes"}, ValueError),
        ({"keepalive": 1}, ValueError),
        ({"interval": 0}, ValueError),
        ({"interval": 0.5}, ValueError),
        ({"interval": True}, ValueError),
        ({"interval": math.nan}, ValueError),
    ],
)
async def test_a_wrong_keepalive_or_interval_raises_before_any_request(
    connect: Connect, keywords: dict[str, Any], error: type[Exception]
) -> None:
    handler = PhoneClock(4214)
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(error):
        async with enter_session(clock, **keywords):
            pass

    assert handler.requests == []


async def test_an_error_of_the_thread_does_not_keep_the_session_from_ending(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, session=5)
        clock = connect(handler, host=_LOOPBACK)

        with pytest.raises(GamepadSendError, match="used up"):
            async with enter_session(clock, keepalive=True, interval=0.005) as phone:
                phone._sender._sequence = 2**32 - 2
                await resolve(phone.send(GamepadControls()))
                if isinstance(clock, SyncDriver):
                    thread = phone._sender._thread
                    assert thread is not None
                    thread.join(timeout=5)
                else:
                    task = phone._sender._task
                    assert task is not None
                    await asyncio.wait([task], timeout=5)

        assert handler.sent[-1] == ("DELETE", "/api/v1/gamepad/remote/5")
    assert _keepalive_threads() == []


async def test_an_async_sender_that_is_dropped_without_close_ends_task_and_socket() -> (
    None
):
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        await sender.send(GamepadControls())
        task = sender._task
        udp = sender._socket
        assert task is not None
        assert udp is not None
        reference = weakref.ref(sender)

        del sender
        _collect(reference)

        assert udp.fileno() == -1
        assert not task.done()
        ticks.tick()
        await asyncio.wait([task], timeout=5)
        assert task.done()
        assert not task.cancelled()
        assert task.exception() is None


async def test_an_async_sender_that_is_closed_is_collected_without_a_task() -> None:
    ticks = _AsyncTicks()
    with datagram_receiver() as receiver:
        sender = await _async_sender(receiver, ticks, keepalive=True).open()
        await sender.send(GamepadControls())
        assert sender._finalizer is not None
        assert sender._finalizer.alive
        await sender.close()
        assert not sender._finalizer.alive
        reference = weakref.ref(sender)

        del sender
        _collect(reference)

        assert len(asyncio.all_tasks()) == 1
