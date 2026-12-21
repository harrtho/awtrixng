"""A helper that remembers pushed apps and pushes them again when asked.

A clock keeps its pushed apps and its held notifications in memory only, so a
restart removes them. A ``PushedAppKeeper`` or an ``AsyncPushedAppKeeper`` wraps
a client and remembers what was pushed through it. ``repush`` pushes the
remembered apps again, in the order in which they were first pushed. Nothing
else changes: the client itself remembers nothing, and an app that is pushed by
``client.apps.push`` is unknown to the keeper.

The keeper starts no thread, task or timer, and watches nothing. It does not
notice a restart. Only the calls of the keeper itself act on the clock.

The memory lives in the process only. It is never written to a file, and the
library backup does not hold it. The apps are copied when they are pushed, so a
later change of an app object does not reach the memory.

The messages and the ``repr`` of the keepers, of ``RepushResult`` and of
``RepushError`` hold no name and no content of an app, and the keepers write no
log line. Two things carry the path of a request, which holds the name of an
app: the error that stopped a push again, which is chained as the ``__cause__``
of ``RepushError``, and the debug log of the client. ``RepushResult`` holds the
names of the entries that failed, in a field that ``repr`` leaves out; pickling
or dumping a result or an error includes them.
"""

import asyncio
import math
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from awtrixng._waiting import check_arguments
from awtrixng.aio import AsyncAwtrixClient
from awtrixng.client import AwtrixClient
from awtrixng.exceptions import (
    AuthenticationError,
    AwtrixError,
    ConnectionFailed,
    ForbiddenError,
    NotFoundError,
    RequestTimeout,
)
from awtrixng.models.apps import AppInfo
from awtrixng.models.notification import Notification, _check_notification_content
from awtrixng.models.pushed_app import PushedApp
from awtrixng.models.types import _parse_duration

# What ends a push again at once: the clock cannot be reached, or the login does
# not work, so every further push would fail alike.
_ABORTING: Final = (
    ConnectionFailed,
    RequestTimeout,
    AuthenticationError,
    ForbiddenError,
)

_Kind = Literal["app", "group", "held"]


@dataclass(frozen=True)
class RepushResult:
    """What a push again of the remembered apps did.

    ``pushed`` counts the entries that the clock took: an app, or the list of one
    ``push_many``, counts once. ``failed`` counts the entries that the clock
    refused, and ``failed_names`` holds their names. ``expired`` counts the
    entries that were dropped from the memory because their lifetime was over,
    see ``PushedAppKeeper.repush``. ``skipped`` counts the entries that
    ``repush(only_missing=True)`` did not send. ``aborted`` is true if the push
    again was stopped before its end because the connection was lost, a request
    timed out or the login was refused; the entries after the one that stopped
    it were not tried. ``unsent`` counts the entries that were not sent because
    of the stop, the one that stopped it included, and is 0 for a push again
    that was not stopped. ``repr`` shows the counts only, as the names are part
    of the memory of the keeper and can name the content of an app.
    """

    pushed: int = 0
    failed: int = 0
    expired: int = 0
    skipped: int = 0
    unsent: int = 0
    aborted: bool = False
    failed_names: tuple[str, ...] = field(default=(), repr=False)


class RepushError(AwtrixError):
    """Remembered apps could not all be pushed again.

    ``result`` is the ``RepushResult`` of what was done up to the end or to the
    stop. What was pushed stays on the clock, and the memory of the keeper is
    not changed by a failure, except by the entries that expired, so ``repush``
    can be called again. With
    ``result.aborted``, ``__cause__`` is the error that stopped the push again,
    and its text can carry the path of the request, which holds the name of an
    app. The text of this error holds numbers only. ``result`` does carry the
    names of the failed entries, so pickling the error, or dumping its
    ``result``, includes them.
    """

    def __init__(self, result: RepushResult) -> None:
        super().__init__(result)
        self.result = result

    def __str__(self) -> str:
        # An entry that a stop kept from being sent was not pushed either.
        missing = self.result.failed + self.result.unsent
        text = f"{missing} remembered entries were not pushed again"
        if self.result.aborted:
            text = "the push again of the remembered apps was stopped, and " + text
        return text


@dataclass
class _Entry:
    """What one call left in the memory.

    It is an app, the apps of a list, or a held notification, which has no apps
    but a ``notification``.
    """

    kind: _Kind
    name: str
    apps: tuple[PushedApp, ...]
    # The time of the push, from the monotonic clock of the client.
    pushed_at: float
    notification: Notification | None = None

    def due(self, now: float) -> "_Entry | None":
        """Return what is to be pushed again at ``now``, or None if all is over.

        An app that has a lifetime comes back with what is left of it, at least
        1 millisecond. In a list, an app whose lifetime is over still takes its
        place, with 1 millisecond, as the clock names the apps of a list by their
        index: dropping it would give the others other names. The entry is
        dropped if none of its apps has time left or is marked.
        """
        if self.notification is not None:
            return self
        elapsed = (now - self.pushed_at) * 1000
        left = [_remaining(app, elapsed) for app in self.apps]
        if all(app is None for app in left):
            return None
        apps = tuple(
            _briefly(original) if app is None else app
            for app, original in zip(left, self.apps, strict=True)
        )
        return _Entry(self.kind, self.name, apps, self.pushed_at)


def _left_alone(entry: _Entry, listed: set[str]) -> bool:
    """Tell whether ``only_missing`` leaves an entry alone.

    It does if the clock lists the app, or all apps of the list, which it names
    by the name and the index. A held notification cannot be looked up, so it is
    always left alone.
    """
    if entry.kind == "app":
        return entry.name in listed
    if entry.kind == "group":
        return all(f"{entry.name}{index}" in listed for index in range(len(entry.apps)))
    return True


def _names(apps: Sequence[AppInfo]) -> set[str]:
    """Return the names of the apps that the clock has, from ``apps.list``.

    An entry with ``present`` false is a place that the clock holds for an app
    that is away. One without the field counts as there.
    """
    return {app.name for app in apps if app.present is not False}


def _check_only_missing(only_missing: object) -> None:
    if type(only_missing) is not bool:
        raise ValueError(
            f"only_missing must be a bool, not {type(only_missing).__name__}"
        )


def _held(notification: Notification) -> Notification | None:
    """Return the copy to push again of a held notification, or None.

    Only a notification with ``hold`` and a ``name`` is remembered: without a name
    it cannot be dismissed, and without ``hold`` it goes by itself. The copy has
    no ``sound`` and no ``wakeup``, so that a push again does not make a noise or
    switch the display on. It is None if nothing is left to show.
    """
    if not isinstance(notification, Notification):
        return None
    if notification.hold is not True or notification.name is None:
        return None
    copy = notification.model_copy(deep=True)
    values = {
        name: getattr(copy, name)
        for name in copy.model_fields_set
        if name not in ("sound", "wakeup")
    }
    quiet = Notification.model_validate(values, by_alias=False, by_name=True)
    try:
        _check_notification_content(quiet)
    except ValueError:
        return None
    return quiet


def _remaining(app: PushedApp, elapsed: float) -> PushedApp | None:
    """Return the app with the lifetime that is left, or None if it is gone.

    An app without a lifetime is returned as it is. A lifetime of 0 means no
    limit. An app whose time is over comes back with 1 millisecond if its
    ``lifetime_expiry`` is ``"mark"``, which keeps it, and is gone otherwise.
    """
    if app.lifetime_ms is None:
        return app
    # The model holds milliseconds, also for what was given as a timedelta.
    lifetime = _parse_duration(app.lifetime_ms)
    if not lifetime:
        return app
    left = lifetime - elapsed
    if left <= 0:
        # An app that the clock marks when its lifetime ends stays there, so it
        # is pushed again, for the shortest time.
        return _briefly(app) if app.lifetime_expiry == "mark" else None
    return app.model_copy(update={"lifetime_ms": max(1, math.ceil(left))})


def _briefly(app: PushedApp) -> PushedApp:
    """Return the app for the shortest lifetime, 1 millisecond."""
    return app.model_copy(update={"lifetime_ms": 1})


class _Memory:
    """The pushed apps that a keeper remembers, in the order of their first push.

    It does no locking and no I/O.
    """

    def __init__(self) -> None:
        self._entries: dict[tuple[_Kind, str], _Entry] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def remember(self, entry: _Entry) -> None:
        # The client refuses an empty list, so no entry is empty.
        assert entry.apps or entry.notification is not None
        # An entry that is replaced keeps its place in the dict.
        self._entries[(entry.kind, entry.name)] = entry

    def forget(self, name: str) -> None:
        for kind in ("app", "group"):
            self._entries.pop((kind, name), None)

    def forget_held(self, name: str) -> None:
        self._entries.pop(("held", name), None)

    def clear(self) -> None:
        self._entries.clear()

    def names(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                entry.name for entry in self._entries.values() if entry.kind != "held"
            )
        )

    def plan(self, now: float) -> tuple[list[_Entry], list[tuple[_Kind, str]]]:
        """Return the entries to push again at ``now`` and the keys that expired.

        Nothing is dropped here, see ``drop``.
        """
        due: list[_Entry] = []
        expired: list[tuple[_Kind, str]] = []
        for key, entry in self._entries.items():
            current = entry.due(now)
            if current is None:
                expired.append(key)
            else:
                due.append(current)
        return due, expired

    def drop(self, keys: list[tuple[_Kind, str]]) -> None:
        for key in keys:
            self._entries.pop(key, None)


class _Tally:
    """The count of a push again, which makes its result and its error."""

    def __init__(self, total: int, expired: int) -> None:
        self._total = total
        self._pushed = 0
        self._expired = expired
        self._skipped = 0
        self._failed: list[str] = []

    def pushed(self) -> None:
        self._pushed += 1

    def skipped(self) -> None:
        self._skipped += 1

    def failed(self, name: str) -> None:
        self._failed.append(name)

    def result(self, *, aborted: bool = False) -> RepushResult:
        done = self._pushed + len(self._failed) + self._skipped
        return RepushResult(
            pushed=self._pushed,
            failed=len(self._failed),
            expired=self._expired,
            skipped=self._skipped,
            unsent=self._total - done if aborted else 0,
            aborted=aborted,
            failed_names=tuple(self._failed),
        )

    def error(self) -> RepushError:
        return RepushError(self.result())

    def stopped(self) -> RepushError:
        return RepushError(self.result(aborted=True))

    @property
    def has_failed(self) -> bool:
        return bool(self._failed)


def _copy(app: PushedApp) -> PushedApp:
    """Return a deep copy of an app.

    A value that is no ``PushedApp`` is returned as it is and left to the client,
    which refuses it before anything is remembered.
    """
    return app.model_copy(deep=True) if isinstance(app, PushedApp) else app


def _copies(apps: Sequence[PushedApp]) -> tuple[PushedApp, ...]:
    """Return copies of the apps of a list.

    Nothing that is no sequence of apps reaches the memory, as the client refuses
    it, so the copy of one is empty.
    """
    if isinstance(apps, Sequence) and not isinstance(apps, str | bytes):
        return tuple(_copy(app) for app in apps)
    return ()


class PushedAppKeeper:
    """Remembers the apps pushed through it, and pushes them again when asked.

    Use it with an ``AwtrixClient``: ``keeper = PushedAppKeeper(client)``, then
    ``keeper.push``, ``keeper.push_many`` and ``keeper.delete`` instead of the
    methods of ``client.apps``. They send the same request and take the same
    arguments, and raise what the client raises. An app is remembered only after
    the clock answered with success: a ``ValueError``, an error answer, a lost
    connection and a timeout remember nothing. After a timeout the clock may
    have taken the app all the same, which the keeper cannot tell.

    ``push`` replaces the remembered app of the same name, which keeps its place
    in the order. ``push_many`` remembers the whole list as one entry, and
    ``delete`` forgets what was pushed under a name, by ``push`` and by
    ``push_many``. An app that is deleted and pushed again goes to the end, as
    it does on the clock.

    The names that the clock derives for a list (``name0``, ``name1`` and so on)
    are not reconciled with other pushes. Entries are kept by kind and name, so a
    list must not share its base name with other pushed names: a later
    ``push("x1")`` replaces the second app of the list ``x`` on the clock, while
    the memory holds both entries, and pushing a shorter list again leaves ``x2``
    on the clock but not in the memory.

    ``send`` and ``dismiss`` do the same for the notifications that are held.
    ``repush`` pushes the remembered entries again, in order. ``forget``,
    ``clear`` and ``names`` act on the memory only and send nothing. ``forget``
    and ``names`` deal with apps, ``clear`` with everything.

    The keeper is safe to use from several threads. The calls that send hold one
    lock, so the order of the memory is the order of the requests. The client
    stays usable on its own, and the keeper does not know what is pushed
    through it.
    """

    def __init__(self, client: AwtrixClient) -> None:
        self._client = client
        self._memory = _Memory()
        # Held while a request is under way, so that the memory and the clock see
        # the calls in the same order. The memory has a short lock of its own.
        self._operations = threading.Lock()
        self._memory_lock = threading.Lock()

    def __repr__(self) -> str:
        with self._memory_lock:
            return f"{type(self).__name__}(entries={len(self._memory)})"

    def push(self, name: str, app: PushedApp) -> None:
        """Push an app, like ``apps.push``, and remember it once the clock took it."""
        copy = _copy(app)
        with self._operations:
            started = self._client._monotonic()
            self._client.apps.push(name, app)
            self._remember(_Entry("app", name, (copy,), started))

    def push_many(self, name: str, apps: Sequence[PushedApp]) -> None:
        """Push a list of apps, like ``apps.push_many``, and remember it as one entry."""
        copies = _copies(apps)
        with self._operations:
            started = self._client._monotonic()
            self._client.apps.push_many(name, apps)
            self._remember(_Entry("group", name, copies, started))

    def delete(self, name: str) -> None:
        """Delete the app of a name, like ``apps.delete``, and forget what was pushed.

        What was pushed under the name by ``push`` and by ``push_many`` is
        forgotten once the clock answered with success.
        """
        with self._operations:
            self._client.apps.delete(name)
            with self._memory_lock:
                self._memory.forget(name)

    def send(self, notification: Notification) -> None:
        """Send a notification, like ``notifications.send``, and remember it if held.

        A notification with ``hold=True`` and a ``name`` is remembered once the
        clock took it, and ``repush`` and ``reboot`` send it again without its
        ``sound`` and its ``wakeup``, so that nothing is played and the display
        is not switched on. It is not remembered if nothing is left to show
        without the sound. A notification that is not held, or has no name, is
        sent and forgotten, as the clock lets it go by itself, or it cannot be
        dismissed by name. Two held notifications of one name are one entry, and
        the last one stays. ``names`` does not list them, and ``forget`` does not
        forget them: ``dismiss`` and ``clear`` do.
        """
        held = _held(notification)
        with self._operations:
            started = self._client._monotonic()
            self._client.notifications.send(notification)
            if held is not None:
                self._remember(_Entry("held", held.name or "", (), started, held))

    def dismiss(self, name: str | None = None) -> None:
        """Dismiss a notification, like ``notifications.dismiss``, and forget it.

        With a name, the held notification of that name is forgotten once the
        clock answered with success or with ``NotFoundError``: the clock holds
        none of that name then, so it must not come back. Without a name the
        clock dismisses the one that is shown, and the keeper cannot tell which
        entry that is, so nothing is forgotten.
        """
        with self._operations:
            try:
                self._client.notifications.dismiss(name)
            except NotFoundError:
                self._forget_held(name)
                raise
            self._forget_held(name)

    def _forget_held(self, name: str | None) -> None:
        if name is not None:
            with self._memory_lock:
                self._memory.forget_held(name)

    def forget(self, name: str) -> None:
        """Forget what was pushed under a name, and send nothing.

        The clock keeps its app. Nothing happens for a name that is not
        remembered.
        """
        with self._memory_lock:
            self._memory.forget(name)

    def clear(self) -> None:
        """Forget everything, and send nothing."""
        with self._memory_lock:
            self._memory.clear()

    def names(self) -> tuple[str, ...]:
        """Return the names that are remembered, in the order of the memory."""
        with self._memory_lock:
            return self._memory.names()

    def repush(self, *, only_missing: bool = False) -> RepushResult:
        """Push the remembered entries to the clock again, in the order of the memory.

        One call to the clock is made for each entry, with a copy of what was
        pushed. An app with a ``lifetime_ms`` comes back with what is left of it,
        counted from the push, and at least 1 millisecond; an app whose lifetime
        is over is dropped from the memory and counted in ``expired``, unless its
        ``lifetime_expiry`` is ``"mark"``: the clock keeps such an app, marked,
        so it is pushed again with 1 millisecond and stays in the memory. In a
        list, an app whose lifetime is over is pushed with 1 millisecond, so that
        the others keep their names, and the list is dropped when none of its
        apps has time left or is marked.

        A refusal of the clock for an entry (any ``ApiError`` but a refused
        login) is counted, and the next entry is tried. A connection that is
        lost, a request that times out and a login that is refused (401 or 403)
        stop the push again, as every further push would fail alike.
        ``RepushError`` is raised if any entry failed or the push again was
        stopped, and carries the ``RepushResult``. A failure changes the memory
        only by the entries that expired, so the call can be repeated. The number
        of apps that the clock keeps is its own limit, which is not checked here.

        With ``only_missing=True``, ``apps.list`` is read first, and an app, or a
        list whose apps all have the names that the clock gave them (``name0``
        and so on), that the clock still lists is left alone and counted in
        ``skipped``. Only the names are compared, not the content. This is for a
        program that noticed a restart by other means: the keeper still watches
        nothing. A held notification cannot be looked up, so it is not sent and
        is counted in ``skipped``. An error of the read of the list is raised as
        it is, and nothing is sent and the memory is left as it was.
        ``only_missing`` must be a ``bool``, otherwise ``ValueError`` is raised
        and nothing is sent.
        """
        _check_only_missing(only_missing)
        with self._operations:
            return self._replay(only_missing=only_missing)

    def reboot(
        self,
        *,
        timeout: float = 120.0,
        interval: float = 1.0,
        wait_for_offline: float = 5.0,
    ) -> RepushResult:
        """Restart the clock, wait until it is back and push the remembered entries again.

        ``device.reboot`` is called, then ``device.wait_until_online`` with the
        three arguments, and then the entries are pushed again as ``repush`` does,
        with its result and its errors. The arguments are those of
        ``wait_until_online``, and are checked before anything is sent
        (``TypeError`` or ``ValueError``). ``wait_for_offline`` is 5 seconds here,
        not 0: with 0 the wait would take the last answers of the old program for
        a clock that is back, and the apps would be pushed to a program that is
        about to end. It must be less than ``timeout``. A restart that is shorter
        than ``interval`` is not noticed, and the wait then lasts the whole
        ``wait_for_offline``: on awtrix-linux in a local container, which was
        back within 0.2 to 0.6 seconds, an ``interval`` of 0.5 or more missed the
        restart in that way, and 0.1 or less did not. A restart of a real clock
        is expected to take seconds, which was not seen.

        Only a restart that this call makes is known to the keeper. If the
        restart fails, the error of ``device.reboot`` is raised and nothing is
        pushed again. If the clock is not back in time, ``RequestTimeout`` is
        raised and the memory is intact, so ``repush`` can be called once the
        clock is back. The cached capabilities are dropped, as ``device.reboot``
        does. A clock that answered but does not take the apps raises
        ``RepushError``.
        """
        check_arguments(
            timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
        )
        with self._operations:
            self._client.device.reboot()
            self._client.device.wait_until_online(
                timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
            )
            return self._replay()

    def _remember(self, entry: _Entry) -> None:
        with self._memory_lock:
            self._memory.remember(entry)

    def _replay(self, *, only_missing: bool = False) -> RepushResult:
        now = self._client._monotonic()
        with self._memory_lock:
            entries, expired = self._memory.plan(now)
        # An error of the read leaves the memory as it was.
        listed = _names(self._client.apps.list()) if only_missing else None
        tally = _Tally(len(entries), len(expired))
        try:
            for entry in entries:
                if listed is not None and _left_alone(entry, listed):
                    tally.skipped()
                    continue
                try:
                    self._send(entry)
                except _ABORTING as error:
                    raise tally.stopped() from error
                except AwtrixError:
                    tally.failed(entry.name)
                else:
                    tally.pushed()
        finally:
            with self._memory_lock:
                self._memory.drop(expired)
        if tally.has_failed:
            raise tally.error()
        return tally.result()

    def _send(self, entry: _Entry) -> None:
        if entry.notification is not None:
            self._client.notifications.send(entry.notification)
        elif entry.kind == "app":
            self._client.apps.push(entry.name, entry.apps[0])
        else:
            self._client.apps.push_many(entry.name, entry.apps)


class AsyncPushedAppKeeper:
    """Remembers the apps pushed through it, and pushes them again when asked.

    The same as ``PushedAppKeeper`` for an ``AsyncAwtrixClient``: the methods that
    send are coroutines, and ``forget``, ``clear`` and ``names`` are plain
    methods. The calls that send are serialised with one lock, so the order of
    the memory is the order of the requests. A task that is cancelled while a
    request is under way can have reached the clock without the keeper
    remembering the app. The keeper is for the tasks of one event loop.
    """

    def __init__(self, client: AsyncAwtrixClient) -> None:
        self._client = client
        self._memory = _Memory()
        self._operations = asyncio.Lock()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(entries={len(self._memory)})"

    async def push(self, name: str, app: PushedApp) -> None:
        """Push an app, like ``apps.push``, and remember it once the clock took it."""
        copy = _copy(app)
        async with self._operations:
            started = self._client._monotonic()
            await self._client.apps.push(name, app)
            self._memory.remember(_Entry("app", name, (copy,), started))

    async def push_many(self, name: str, apps: Sequence[PushedApp]) -> None:
        """Push a list of apps, like ``apps.push_many``, and remember it as one entry."""
        copies = _copies(apps)
        async with self._operations:
            started = self._client._monotonic()
            await self._client.apps.push_many(name, apps)
            self._memory.remember(_Entry("group", name, copies, started))

    async def delete(self, name: str) -> None:
        """Delete the app of a name, like ``apps.delete``, and forget what was pushed.

        What was pushed under the name by ``push`` and by ``push_many`` is
        forgotten once the clock answered with success.
        """
        async with self._operations:
            await self._client.apps.delete(name)
            self._memory.forget(name)

    async def send(self, notification: Notification) -> None:
        """Send a notification, like ``notifications.send``, and remember it if held.

        Works like ``PushedAppKeeper.send``, which describes what is remembered.
        """
        held = _held(notification)
        async with self._operations:
            started = self._client._monotonic()
            await self._client.notifications.send(notification)
            if held is not None:
                self._memory.remember(
                    _Entry("held", held.name or "", (), started, held)
                )

    async def dismiss(self, name: str | None = None) -> None:
        """Dismiss a notification, like ``notifications.dismiss``, and forget it.

        Works like ``PushedAppKeeper.dismiss``, which describes what is forgotten.
        """
        async with self._operations:
            try:
                await self._client.notifications.dismiss(name)
            except NotFoundError:
                self._forget_held(name)
                raise
            self._forget_held(name)

    def _forget_held(self, name: str | None) -> None:
        if name is not None:
            self._memory.forget_held(name)

    def forget(self, name: str) -> None:
        """Forget what was pushed under a name, and send nothing.

        The clock keeps its app. Nothing happens for a name that is not
        remembered.
        """
        self._memory.forget(name)

    def clear(self) -> None:
        """Forget everything, and send nothing."""
        self._memory.clear()

    def names(self) -> tuple[str, ...]:
        """Return the names that are remembered, in the order of the memory."""
        return self._memory.names()

    async def repush(self, *, only_missing: bool = False) -> RepushResult:
        """Push the remembered entries to the clock again, in the order of the memory.

        Works like ``PushedAppKeeper.repush``, which describes the lifetimes, the
        errors and ``only_missing``.
        """
        _check_only_missing(only_missing)
        async with self._operations:
            return await self._replay(only_missing=only_missing)

    async def reboot(
        self,
        *,
        timeout: float = 120.0,
        interval: float = 1.0,
        wait_for_offline: float = 5.0,
    ) -> RepushResult:
        """Restart the clock, wait until it is back and push the remembered entries again.

        Works like ``PushedAppKeeper.reboot``, which describes the arguments, the
        errors and the limits of the wait. A task that is cancelled while the
        restart is under way can still have reached the clock, which then restarts
        without the entries being pushed again.
        """
        check_arguments(
            timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
        )
        async with self._operations:
            await self._client.device.reboot()
            await self._client.device.wait_until_online(
                timeout=timeout, interval=interval, wait_for_offline=wait_for_offline
            )
            return await self._replay()

    async def _replay(self, *, only_missing: bool = False) -> RepushResult:
        entries, expired = self._memory.plan(self._client._monotonic())
        # An error of the read leaves the memory as it was.
        listed = _names(await self._client.apps.list()) if only_missing else None
        tally = _Tally(len(entries), len(expired))
        try:
            for entry in entries:
                if listed is not None and _left_alone(entry, listed):
                    tally.skipped()
                    continue
                try:
                    await self._send(entry)
                except _ABORTING as error:
                    raise tally.stopped() from error
                except AwtrixError:
                    tally.failed(entry.name)
                else:
                    tally.pushed()
        finally:
            self._memory.drop(expired)
        if tally.has_failed:
            raise tally.error()
        return tally.result()

    async def _send(self, entry: _Entry) -> None:
        if entry.notification is not None:
            await self._client.notifications.send(entry.notification)
        elif entry.kind == "app":
            await self._client.apps.push(entry.name, entry.apps[0])
        else:
            await self._client.apps.push_many(entry.name, entry.apps)


__all__ = [
    "AsyncPushedAppKeeper",
    "PushedAppKeeper",
    "RepushError",
    "RepushResult",
]
