"""The ``apps`` methods of the clients."""

import builtins
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from awtrixng._requests.apps import (
    delete_app,
    get_builtin_config,
    list_apps,
    next_app,
    previous_app,
    push_app,
    push_apps,
    set_app_enabled,
    set_app_order,
    show_app,
    update_builtin_config,
)
from awtrixng.models.apps import AppInfo, BuiltinAppConfig, ConfigWriteResult
from awtrixng.models.pushed_app import PushedApp

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class AppsResource:
    """The apps of the clock. Use it as ``client.apps``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self) -> builtins.list[AppInfo]:
        """Read the apps of the clock.

        There is one entry per app, in the order of the clock. The upstream
        guide shows the slots counting from 0 and the apps that were not
        arranged coming last, with no slot. On awtrix-linux, the apps of an
        arrangement came first with their slots from 0 on, and the others
        followed with no slot: the built-in apps and the pushed apps in the
        order of their push. Nothing is sorted
        here, and the list is not paginated: the clock answers with all
        entries at once. An empty list is a valid answer.

        A name that the clock holds a place for in its arrangement while the
        app is away, because it was deleted or never pushed, is listed with
        ``present`` false and ``origin`` ``None``, as seen on awtrix-linux. An
        app that was pushed under the name of a built-in app replaces the
        built-in one in the list, as seen there, until it is deleted. The
        fields of scripts and modules follow the upstream documentation. They
        were not seen on awtrix-linux, which showed none of them.

        ``InvalidResponseError`` is raised if the answer is not a list of
        objects.
        """
        return self._client._send(list_apps())

    def push(self, name: str, app: PushedApp) -> None:
        """Push an app to the clock, which shows it in its rotation.

        An app of the same name is replaced completely: a field that is left
        out goes back to its default, as seen on awtrix-linux, where an icon
        was gone after a push without one. The app keeps its place in a list
        of the order, if it is in one. By the upstream description, and not
        observed here, it lives in the memory of the clock and is gone after a
        restart. The clock keeps no more than 50 pushed apps: a push beyond
        that is answered with ``InsufficientStorageError``, and replacing an
        app still works then. Names that are shown by the clock itself, such as
        ``Time``, were accepted on awtrix-linux, and the pushed app took the
        place of the built-in one until it was deleted.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for anything but a ``PushedApp``, and
        for one that holds nothing to show, see ``PushedApp``. The app is
        checked again here, so a change in place or a failed assignment is
        found. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``.

        An app with a ``layout`` is sent to a clock of the platform ``tc002`` or
        ``linux`` and to one whose platform is not known. For ``esp32`` and
        ``esp32s3``, ``UnsupportedFeatureError`` is raised after the platform
        has been read, and the app is not sent.

        A ``duration_ms`` or a ``lifetime_ms`` above 2147483647 is sent to a
        clock of the platform ``linux`` and to one whose platform is not known.
        For ``esp32``, ``esp32s3`` and ``tc002``, ``UnsupportedFeatureError`` is
        raised after the platform has been read, and the app is not sent. By
        the source of the upstream firmware, and not tried on a clock, these
        builds keep the value in 32 bits: it is cut to 32 bits, so a lifetime
        can turn negative (the app is kept for good), a duration negative (the
        usual duration applies), or either small (it ends early). A ``linux``
        clock on a 32-bit host is not protected. A value up to 2147483647 does
        not by itself make the client read the platform. With a ``layout`` as
        well, the rule of layouts is checked first.
        """
        self._client._send(push_app(name, app))

    def push_many(self, name: str, apps: Sequence[PushedApp]) -> None:
        """Push several apps at once, which the clock names ``name0``, ``name1``...

        The clock makes the apps ``name0``, ``name1`` and so on, in the order
        of the sequence, and one app still gets the name ``name0``, not
        ``name``. Nothing is returned. The request is all or nothing: if one
        app is refused or the clock is full, none of them is stored, as seen on
        awtrix-linux, which also left the apps that were there before as they
        were. Together with the apps that are there, they count against the
        limit of 50 pushed apps, see ``push``. If any of the apps holds a
        ``layout``, or a ``duration_ms`` or ``lifetime_ms`` above 2147483647,
        the platform rules of ``push`` apply to the whole list.

        A push does not replace the apps of an earlier push as a set. Each app
        replaces the one of its name, but an app that has no counterpart is
        left: on awtrix-linux, pushing three apps and then two to the same name
        left ``name2`` as it was. Pushing an object to ``name`` and a list to
        the same name made apps ``name``, ``name0`` and so on, side by side. A
        name that was pushed on its own, such as ``name1``, is replaced by the
        app of that index. ``delete`` of ``name`` removes the apps that a list
        made, also if one in the middle is gone, and the app ``name`` itself,
        but it left apps that were pushed on their own under such a name. An
        app that is deleted and pushed again goes to the end of the pushed
        apps, and a deleted app stays in a list of the order, marked as absent.
        So deleting the base name is not a clean way to replace a set. To end
        stale apps, delete them by their names, ``name2`` in the example.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for something that is not a non-empty
        sequence of ``PushedApp`` (a text and a single app are refused), and
        for an app that holds nothing to show, see ``PushedApp``. The message
        names the index of the app. It is also raised if the base name and the
        digits of the highest index have more than 32 characters together: the
        clock took longer names for the apps of a list, but it cannot delete an
        app by a name that is longer than 32 characters, only by the base name.
        A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``. By the upstream documentation, and not seen
        on a clock, that limit is 8192 bytes on an ESP32; awtrix-linux took
        texts of 8 KB, 100 KB and 1 MB.
        """
        self._client._send(push_apps(name, apps))

    def delete(self, name: str) -> None:
        """Delete the app of a name.

        Nothing is raised if the clock has no app of that name, and nothing is
        raised for the name of a built-in app, which stays: the clock answers
        with success and changes nothing, so a typo is not noticed. The apps
        that a list was pushed under the name, see ``push_many``, are deleted
        with it. An app that is in a list of the order stays in it, marked as
        absent.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses.
        """
        self._client._send(delete_app(name))

    def show(self, name: str, fast: bool = False) -> None:
        """Switch the display to the app of a name.

        On awtrix-linux, the app was shown at once and stayed for its display
        time, which started again with the call. By the upstream guide, the
        rotation goes on after that when automatic transition is on, and it
        did on awtrix-linux. With ``fast`` the display jumped to the app there.
        Without it the clock played its transition, which took about half a
        second. The name of a built-in app such as ``Time`` worked there, and
        so did a pushed app that was not part of an order. Names were case
        sensitive. An app of a list was addressed by the name that the clock
        gave it, such as ``name0``, and not by the base name, see
        ``push_many``.

        ``NotFoundError`` is raised if the clock has no such app that it can
        show. On awtrix-linux that was also the case for an app that was turned
        off in the order, and the display was not changed. A name is not checked
        before the request, so a typo is found by that error. By the upstream
        description, an app that runs only on demand is started this way, which
        can fail with ``InsufficientStorageError`` or ``UnavailableError``; that
        was not seen on awtrix-linux. While a notification was held on the
        display there, the call was accepted, and the notification stayed in
        front until it was dismissed.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``, and for a ``fast`` that is not a ``bool``.
        The check of ``fast`` is strict because awtrix-linux read a number, a
        text or ``null`` there as false, and so changed what was asked for
        without a sign.
        """
        self._client._send(show_app(name, fast))

    def next(self) -> None:
        """Switch the display to the next app of the rotation.

        On awtrix-linux, the clock played its transition, and after the last
        app came the first one again. Apps that were turned off were skipped,
        and the apps of an order came before the others. With one app left in
        the rotation, nothing changed. The answer was a success in every case,
        also with no app to show, so nothing is raised for that. A
        notification that was held on the display kept its place there, and
        the current app did not change.
        """
        self._client._send(next_app())

    def previous(self) -> None:
        """Switch the display to the previous app of the rotation.

        The same as ``next``, in the other direction: on awtrix-linux, the
        last app came before the first one. By the upstream guide, the
        rotation then runs on in its usual direction, starting from the app
        that this call has shown.
        """
        self._client._send(previous_app())

    def set_enabled(self, name: str, enabled: bool) -> None:
        """Switch one app on or off.

        Switched off, an app stays in the list of ``list`` with ``enabled`` and
        ``in_loop`` false, and the rotation skips it, as seen on awtrix-linux,
        where ``show`` also raised ``NotFoundError`` for it. It keeps its slot
        in an order and its place in the list. Switched on again, it is in the
        rotation as before. The call is idempotent: the clock answered with
        success when the app was already in the state that was asked for. This
        works for the built-in apps too, such as ``Date``. Names are case
        sensitive.

        The name need not belong to an app that is there. On awtrix-linux, a
        switch off for such a name made an entry with ``present`` false in the
        list, and the switch on removed the entry. An app that was deleted
        while it was switched off kept that state: pushed again, it started
        switched off. A name is not checked before the request, so a typo is not
        noticed. A switch off by this call does not change an order. Writing
        ``disabled`` in ``set_order`` switches on every app that it does not
        name, also one that was switched off here, see ``set_order``.

        By the upstream description, the change is kept across restarts. When
        the clock applied the change but could not save it, it answers with 507
        and the text "applied, not saved yet", and ``NotPersistedError`` is
        raised, a subclass of ``InsufficientStorageError``. On awtrix-linux
        with a data folder that could not be written to, that answer was seen,
        and the list of the apps showed the change. By the upstream
        description, the change is lost with a restart then, which was not
        tried. The call is idempotent, so it can be repeated after storage was
        freed. It is not retried. Another 507 raises
        ``InsufficientStorageError``.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``, and for an ``enabled`` that is not a
        ``bool``. The name is checked first. The check is strict because
        awtrix-linux answered a number, a text, ``null``, an object, a list
        or an empty body with 422 ``validationFailed``, which the library
        raises as ``InvalidValueError``, so each would be a mistake.

        Nothing here was seen on a hardware clock.
        """
        self._client._send(set_app_enabled(name, enabled))

    def set_order(
        self, disabled: Sequence[str], order: Sequence[str] | None = None
    ) -> None:
        """Set the apps that are switched off, and the order of the apps.

        ``disabled`` is the complete list of the switched-off apps, and every
        app that it does not name is switched on, also one that was off
        before, for example by ``set_enabled``. To change one app, use
        ``set_enabled``. ``disabled`` is required: the clock refused a body
        with only ``order`` with 400. Names in ``disabled`` that no app has were
        kept on awtrix-linux, listed with ``enabled`` and ``present`` false.

        ``order`` is the list of the apps that come first, in that order, with
        the slots 0, 1 and so on. Apps that it does not name follow with no
        slot. On awtrix-linux, a name that appeared twice got a slot for each
        place, and a name that no app had kept its slot, listed with
        ``present`` false. Without ``order``, the key is left out and the clock
        kept the order that it had. ``order=[]`` clears the order. An app that
        is named in both lists is switched off and keeps its slot. By the
        upstream documentation, and not seen on a clock, the TC002 ignores the
        apps Date, Temperature, Humidity and Battery in an order. By the
        upstream description, both lists are kept across restarts, which was
        not tried on awtrix-linux. Nothing is returned.

        On awtrix-linux, the clock took no more than it was asked for in any
        size that was tried, 5000 names and 100 KB in a body, and it was atomic:
        an answer of 400 left the earlier state as it was. By the upstream
        documentation, and not seen on a clock, a body is limited to 8192
        bytes on an ESP32. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``, before it is sent, and so is one beyond 2 MiB
        for a platform other than ``linux``.

        ``ValueError`` is raised, and nothing is sent, for a ``disabled`` or an
        ``order`` that is not a list or a tuple (a text, a set, a dict and a
        generator are refused, and ``None`` is refused for ``disabled``), for an
        element that is not text, and for a name that ``AppName`` refuses, which
        includes ``active``, ``next``, ``previous`` and ``order``. The clock
        took longer names, names with spaces and these four words in both
        lists, which the library does not send. The message names the argument
        and the index, and never the element, not even a reserved word.
        ``disabled`` is checked first.

        When the clock applied the change but could not save it, it answers
        with 507 and the text "applied, not saved yet", and
        ``NotPersistedError`` is raised, a subclass of
        ``InsufficientStorageError``. On awtrix-linux with a data folder that
        could not be written to, that answer was seen, and the list of the
        apps showed both changes. By the upstream description, they are lost
        with a restart then, which was not tried. The call is idempotent, so
        it can be repeated after storage was freed. It is not retried. Another
        507 raises ``InsufficientStorageError``.

        Nothing here was seen on a hardware clock.
        """
        self._client._send(set_app_order(disabled, order))

    def builtin_config(self, name: str) -> BuiltinAppConfig:
        """Read the settings of a built-in app, and their values now.

        The answer lists each setting with its type, its factory value and its
        current value, see ``BuiltinAppConfig``. Built-in apps are named as in
        ``list``, such as ``Time`` and ``Date``, and names are case sensitive.
        Which settings there are depends on the clock and its profile, so
        nothing here is fixed. On awtrix-linux, ``Time`` listed 17 settings and
        ``Date`` 13, and neither had a ``clockFace``. By the upstream
        description, and not seen on a clock, a TC002 offers ``Time`` only. A
        built-in app without settings is answered with an empty ``fields``,
        which upstream names for ``Status`` on a TC002.

        ``NotFoundError`` is raised for a name that is not a built-in app of
        this clock. On awtrix-linux, that was the case for ``Temperature``,
        ``Humidity``, ``Battery`` and ``Status``, which the clock lacks, for
        a name in another case and for a made-up name. Upstream also names a
        missing sensor. A pushed app with the name of a built-in app hides its
        settings: awtrix-linux answered 404 until the pushed app was deleted.
        An app that is switched off can be read, as seen there. The values
        are global settings of the clock: on awtrix-linux, a change made
        by ``update_builtin_config`` showed in the raw settings of the clock.
        Reading changes nothing.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``. The message does not repeat a name that is
        not reserved, and shows a reserved one. An answer that is not an
        object raises ``InvalidResponseError``. There is no 507 answer in the
        upstream description of this route, so one raises
        ``InsufficientStorageError`` as for any request.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(get_builtin_config(name))

    def update_builtin_config(
        self, name: str, changes: Mapping[str, object]
    ) -> ConfigWriteResult:
        """Change settings of a built-in app, and return what the clock answers.

        ``changes`` holds each setting at its place: ``{"time24h": False}``, or
        ``{"weekdayBar": {"show": False}}`` for one in an object. The ``path``
        of a field of ``builtin_config`` says where a setting goes, and its
        ``key`` is that path joined by dots. A dotted key such as
        ``"weekdayBar.show"`` is a shorthand that is expanded here, at every
        level, as awtrix-linux refused a dotted key at the top with 422 and the
        key as ``field``. Dotted keys and nested mappings with the same prefix
        are merged, and a path that is given twice is refused. Settings that are
        left out keep their value, also those of an object: a partial
        ``weekdayBar`` changed only the members that it held, as seen on
        awtrix-linux. Nothing is checked against the settings of the app, which
        depend on the clock, so a wrong key is answered by the clock.

        The values: a ``bool`` for ``bool`` settings, a whole number or a text
        for a ``select`` as its ``options`` are, a list of lowercase day names
        for ``days``, and for a ``color`` a ``Color``, an ``Hsv``, a ``"#RRGGBB"``
        text or a number from 0 to 16777215. ``None`` is sent as ``null``, which
        only a color with ``nullable`` accepts: awtrix-linux answered 422 for
        another setting. Texts are sent as they are, never read as a color.
        awtrix-linux took ``"FF0000"`` and ``"#F00"`` as colors, matched the
        options of a ``select`` without regard to case and stored them in lower
        case, and kept each day once, in the order of the week. It refused a
        float, a number for a ``bool`` and a text for a number everywhere
        that was tried, so a float is refused here. For a color, it changed a
        number beyond 0 to 16777215 without a sign, for example 16777216 to 0
        and -1 to 0. A select refused such a number with 422. This method does
        not know the type of a setting, so a whole number beyond 0 to 16777215
        is refused for every setting. That is a known limit for a number that
        needs a wider range. A list of three numbers or with ``"HSV"`` is
        refused here too, as ``Color`` and ``Hsv`` say the same: use them.

        The change is for the global settings of the clock, which are not owned
        by the app. On awtrix-linux, it showed in the raw settings of the
        clock at once and was still there after the clock was restarted. The
        weekday bars of ``Time`` and ``Date`` were separate settings there, and
        a name that a pushed app also had could not be changed (404).
        It is all or nothing: if one setting is wrong, nothing is changed. The
        clock names the first wrong one in ``field`` of an ``InvalidValueError``,
        as ``weekdayBar.show``. An unknown setting was named before a wrong
        value there, whatever their order in the body, and the name of an
        unknown key inside an object came as ``weekdayBar.nope``. Repeating a
        change is harmless. A body of 16 levels of objects was answered with
        400 ``invalidJson``, while 15 levels were read.

        The answer is a ``ConfigWriteResult``. Its ``error`` is only filled for a
        script, which is not part of this method, and was ``None`` here, so
        ``raise_for_error`` does nothing for a built-in app. By the upstream
        description, a script is restarted after a change of its settings,
        which is not a risk for a built-in app, and is left to the methods for
        scripts.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, and for ``changes`` that are not a
        mapping, are empty (also in an object), hold a key that is not a
        non-empty text or has an empty part, a path twice, or a value that is
        none of the above. The name is checked first. The message names the
        key path and never a value. The mapping is not changed, and the body is
        made when the method is called.

        ``NotFoundError`` is raised for an app that is not there. The upstream
        description names 403 for the setup mode of the clock, which was not
        seen, and no 507 for this route, so one raises
        ``InsufficientStorageError`` as for any request.

        Nothing here was seen on a hardware clock.
        """
        return self._client._send(update_builtin_config(name, changes))


class AsyncAppsResource:
    """The apps of the clock. Use it as ``client.apps``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self) -> builtins.list[AppInfo]:
        """Read the apps of the clock.

        There is one entry per app, in the order of the clock. The upstream
        guide shows the slots counting from 0 and the apps that were not
        arranged coming last, with no slot. On awtrix-linux, the apps of an
        arrangement came first with their slots from 0 on, and the others
        followed with no slot: the built-in apps and the pushed apps in the
        order of their push. Nothing is sorted
        here, and the list is not paginated: the clock answers with all
        entries at once. An empty list is a valid answer.

        A name that the clock holds a place for in its arrangement while the
        app is away, because it was deleted or never pushed, is listed with
        ``present`` false and ``origin`` ``None``, as seen on awtrix-linux. An
        app that was pushed under the name of a built-in app replaces the
        built-in one in the list, as seen there, until it is deleted. The
        fields of scripts and modules follow the upstream documentation. They
        were not seen on awtrix-linux, which showed none of them.

        ``InvalidResponseError`` is raised if the answer is not a list of
        objects.
        """
        return await self._client._send(list_apps())

    async def push(self, name: str, app: PushedApp) -> None:
        """Push an app to the clock, which shows it in its rotation.

        An app of the same name is replaced completely: a field that is left
        out goes back to its default, as seen on awtrix-linux, where an icon
        was gone after a push without one. The app keeps its place in a list
        of the order, if it is in one. By the upstream description, and not
        observed here, it lives in the memory of the clock and is gone after a
        restart. The clock keeps no more than 50 pushed apps: a push beyond
        that is answered with ``InsufficientStorageError``, and replacing an
        app still works then. Names that are shown by the clock itself, such as
        ``Time``, were accepted on awtrix-linux, and the pushed app took the
        place of the built-in one until it was deleted.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for anything but a ``PushedApp``, and
        for one that holds nothing to show, see ``PushedApp``. The app is
        checked again here, so a change in place or a failed assignment is
        found. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``.

        An app with a ``layout`` is sent to a clock of the platform ``tc002`` or
        ``linux`` and to one whose platform is not known. For ``esp32`` and
        ``esp32s3``, ``UnsupportedFeatureError`` is raised after the platform
        has been read, and the app is not sent.

        A ``duration_ms`` or a ``lifetime_ms`` above 2147483647 is sent to a
        clock of the platform ``linux`` and to one whose platform is not known.
        For ``esp32``, ``esp32s3`` and ``tc002``, ``UnsupportedFeatureError`` is
        raised after the platform has been read, and the app is not sent. By
        the source of the upstream firmware, and not tried on a clock, these
        builds keep the value in 32 bits: it is cut to 32 bits, so a lifetime
        can turn negative (the app is kept for good), a duration negative (the
        usual duration applies), or either small (it ends early). A ``linux``
        clock on a 32-bit host is not protected. A value up to 2147483647 does
        not by itself make the client read the platform. With a ``layout`` as
        well, the rule of layouts is checked first.
        """
        await self._client._send(push_app(name, app))

    async def push_many(self, name: str, apps: Sequence[PushedApp]) -> None:
        """Push several apps at once, which the clock names ``name0``, ``name1``...

        The clock makes the apps ``name0``, ``name1`` and so on, in the order
        of the sequence, and one app still gets the name ``name0``, not
        ``name``. Nothing is returned. The request is all or nothing: if one
        app is refused or the clock is full, none of them is stored, as seen on
        awtrix-linux, which also left the apps that were there before as they
        were. Together with the apps that are there, they count against the
        limit of 50 pushed apps, see ``push``. If any of the apps holds a
        ``layout``, or a ``duration_ms`` or ``lifetime_ms`` above 2147483647,
        the platform rules of ``push`` apply to the whole list.

        A push does not replace the apps of an earlier push as a set. Each app
        replaces the one of its name, but an app that has no counterpart is
        left: on awtrix-linux, pushing three apps and then two to the same name
        left ``name2`` as it was. Pushing an object to ``name`` and a list to
        the same name made apps ``name``, ``name0`` and so on, side by side. A
        name that was pushed on its own, such as ``name1``, is replaced by the
        app of that index. ``delete`` of ``name`` removes the apps that a list
        made, also if one in the middle is gone, and the app ``name`` itself,
        but it left apps that were pushed on their own under such a name. An
        app that is deleted and pushed again goes to the end of the pushed
        apps, and a deleted app stays in a list of the order, marked as absent.
        So deleting the base name is not a clean way to replace a set. To end
        stale apps, delete them by their names, ``name2`` in the example.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for something that is not a non-empty
        sequence of ``PushedApp`` (a text and a single app are refused), and
        for an app that holds nothing to show, see ``PushedApp``. The message
        names the index of the app. It is also raised if the base name and the
        digits of the highest index have more than 32 characters together: the
        clock took longer names for the apps of a list, but it cannot delete an
        app by a name that is longer than 32 characters, only by the base name.
        A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``. By the upstream documentation, and not seen
        on a clock, that limit is 8192 bytes on an ESP32; awtrix-linux took
        texts of 8 KB, 100 KB and 1 MB.
        """
        await self._client._send(push_apps(name, apps))

    async def delete(self, name: str) -> None:
        """Delete the app of a name.

        Nothing is raised if the clock has no app of that name, and nothing is
        raised for the name of a built-in app, which stays: the clock answers
        with success and changes nothing, so a typo is not noticed. The apps
        that a list was pushed under the name, see ``push_many``, are deleted
        with it. An app that is in a list of the order stays in it, marked as
        absent.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses.
        """
        await self._client._send(delete_app(name))

    async def show(self, name: str, fast: bool = False) -> None:
        """Switch the display to the app of a name.

        On awtrix-linux, the app was shown at once and stayed for its display
        time, which started again with the call. By the upstream guide, the
        rotation goes on after that when automatic transition is on, and it
        did on awtrix-linux. With ``fast`` the display jumped to the app there.
        Without it the clock played its transition, which took about half a
        second. The name of a built-in app such as ``Time`` worked there, and
        so did a pushed app that was not part of an order. Names were case
        sensitive. An app of a list was addressed by the name that the clock
        gave it, such as ``name0``, and not by the base name, see
        ``push_many``.

        ``NotFoundError`` is raised if the clock has no such app that it can
        show. On awtrix-linux that was also the case for an app that was turned
        off in the order, and the display was not changed. A name is not checked
        before the request, so a typo is found by that error. By the upstream
        description, an app that runs only on demand is started this way, which
        can fail with ``InsufficientStorageError`` or ``UnavailableError``; that
        was not seen on awtrix-linux. While a notification was held on the
        display there, the call was accepted, and the notification stayed in
        front until it was dismissed.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``, and for a ``fast`` that is not a ``bool``.
        The check of ``fast`` is strict because awtrix-linux read a number, a
        text or ``null`` there as false, and so changed what was asked for
        without a sign.
        """
        await self._client._send(show_app(name, fast))

    async def next(self) -> None:
        """Switch the display to the next app of the rotation.

        On awtrix-linux, the clock played its transition, and after the last
        app came the first one again. Apps that were turned off were skipped,
        and the apps of an order came before the others. With one app left in
        the rotation, nothing changed. The answer was a success in every case,
        also with no app to show, so nothing is raised for that. A
        notification that was held on the display kept its place there, and
        the current app did not change.
        """
        await self._client._send(next_app())

    async def previous(self) -> None:
        """Switch the display to the previous app of the rotation.

        The same as ``next``, in the other direction: on awtrix-linux, the
        last app came before the first one. By the upstream guide, the
        rotation then runs on in its usual direction, starting from the app
        that this call has shown.
        """
        await self._client._send(previous_app())

    async def set_enabled(self, name: str, enabled: bool) -> None:
        """Switch one app on or off.

        Switched off, an app stays in the list of ``list`` with ``enabled`` and
        ``in_loop`` false, and the rotation skips it, as seen on awtrix-linux,
        where ``show`` also raised ``NotFoundError`` for it. It keeps its slot
        in an order and its place in the list. Switched on again, it is in the
        rotation as before. The call is idempotent: the clock answered with
        success when the app was already in the state that was asked for. This
        works for the built-in apps too, such as ``Date``. Names are case
        sensitive.

        The name need not belong to an app that is there. On awtrix-linux, a
        switch off for such a name made an entry with ``present`` false in the
        list, and the switch on removed the entry. An app that was deleted
        while it was switched off kept that state: pushed again, it started
        switched off. A name is not checked before the request, so a typo is not
        noticed. A switch off by this call does not change an order. Writing
        ``disabled`` in ``set_order`` switches on every app that it does not
        name, also one that was switched off here, see ``set_order``.

        By the upstream description, the change is kept across restarts. When
        the clock applied the change but could not save it, it answers with 507
        and the text "applied, not saved yet", and ``NotPersistedError`` is
        raised, a subclass of ``InsufficientStorageError``. On awtrix-linux
        with a data folder that could not be written to, that answer was seen,
        and the list of the apps showed the change. By the upstream
        description, the change is lost with a restart then, which was not
        tried. The call is idempotent, so it can be repeated after storage was
        freed. It is not retried. Another 507 raises
        ``InsufficientStorageError``.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``, and for an ``enabled`` that is not a
        ``bool``. The name is checked first. The check is strict because
        awtrix-linux answered a number, a text, ``null``, an object, a list
        or an empty body with 422 ``validationFailed``, which the library
        raises as ``InvalidValueError``, so each would be a mistake.

        Nothing here was seen on a hardware clock.
        """
        await self._client._send(set_app_enabled(name, enabled))

    async def set_order(
        self, disabled: Sequence[str], order: Sequence[str] | None = None
    ) -> None:
        """Set the apps that are switched off, and the order of the apps.

        ``disabled`` is the complete list of the switched-off apps, and every
        app that it does not name is switched on, also one that was off
        before, for example by ``set_enabled``. To change one app, use
        ``set_enabled``. ``disabled`` is required: the clock refused a body
        with only ``order`` with 400. Names in ``disabled`` that no app has were
        kept on awtrix-linux, listed with ``enabled`` and ``present`` false.

        ``order`` is the list of the apps that come first, in that order, with
        the slots 0, 1 and so on. Apps that it does not name follow with no
        slot. On awtrix-linux, a name that appeared twice got a slot for each
        place, and a name that no app had kept its slot, listed with
        ``present`` false. Without ``order``, the key is left out and the clock
        kept the order that it had. ``order=[]`` clears the order. An app that
        is named in both lists is switched off and keeps its slot. By the
        upstream documentation, and not seen on a clock, the TC002 ignores the
        apps Date, Temperature, Humidity and Battery in an order. By the
        upstream description, both lists are kept across restarts, which was
        not tried on awtrix-linux. Nothing is returned.

        On awtrix-linux, the clock took no more than it was asked for in any
        size that was tried, 5000 names and 100 KB in a body, and it was atomic:
        an answer of 400 left the earlier state as it was. By the upstream
        documentation, and not seen on a clock, a body is limited to 8192
        bytes on an ESP32. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``, before it is sent, and so is one beyond 2 MiB
        for a platform other than ``linux``.

        ``ValueError`` is raised, and nothing is sent, for a ``disabled`` or an
        ``order`` that is not a list or a tuple (a text, a set, a dict and a
        generator are refused, and ``None`` is refused for ``disabled``), for an
        element that is not text, and for a name that ``AppName`` refuses, which
        includes ``active``, ``next``, ``previous`` and ``order``. The clock
        took longer names, names with spaces and these four words in both
        lists, which the library does not send. The message names the argument
        and the index, and never the element, not even a reserved word.
        ``disabled`` is checked first.

        When the clock applied the change but could not save it, it answers
        with 507 and the text "applied, not saved yet", and
        ``NotPersistedError`` is raised, a subclass of
        ``InsufficientStorageError``. On awtrix-linux with a data folder that
        could not be written to, that answer was seen, and the list of the
        apps showed both changes. By the upstream description, they are lost
        with a restart then, which was not tried. The call is idempotent, so
        it can be repeated after storage was freed. It is not retried. Another
        507 raises ``InsufficientStorageError``.

        Nothing here was seen on a hardware clock.
        """
        await self._client._send(set_app_order(disabled, order))

    async def builtin_config(self, name: str) -> BuiltinAppConfig:
        """Read the settings of a built-in app, and their values now.

        The answer lists each setting with its type, its factory value and its
        current value, see ``BuiltinAppConfig``. Built-in apps are named as in
        ``list``, such as ``Time`` and ``Date``, and names are case sensitive.
        Which settings there are depends on the clock and its profile, so
        nothing here is fixed. On awtrix-linux, ``Time`` listed 17 settings and
        ``Date`` 13, and neither had a ``clockFace``. By the upstream
        description, and not seen on a clock, a TC002 offers ``Time`` only. A
        built-in app without settings is answered with an empty ``fields``,
        which upstream names for ``Status`` on a TC002.

        ``NotFoundError`` is raised for a name that is not a built-in app of
        this clock. On awtrix-linux, that was the case for ``Temperature``,
        ``Humidity``, ``Battery`` and ``Status``, which the clock lacks, for
        a name in another case and for a made-up name. Upstream also names a
        missing sensor. A pushed app with the name of a built-in app hides its
        settings: awtrix-linux answered 404 until the pushed app was deleted.
        An app that is switched off can be read, as seen there. The values
        are global settings of the clock: on awtrix-linux, a change made
        by ``update_builtin_config`` showed in the raw settings of the clock.
        Reading changes nothing.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, which includes ``active``, ``next``,
        ``previous`` and ``order``. The message does not repeat a name that is
        not reserved, and shows a reserved one. An answer that is not an
        object raises ``InvalidResponseError``. There is no 507 answer in the
        upstream description of this route, so one raises
        ``InsufficientStorageError`` as for any request.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(get_builtin_config(name))

    async def update_builtin_config(
        self, name: str, changes: Mapping[str, object]
    ) -> ConfigWriteResult:
        """Change settings of a built-in app, and return what the clock answers.

        ``changes`` holds each setting at its place: ``{"time24h": False}``, or
        ``{"weekdayBar": {"show": False}}`` for one in an object. The ``path``
        of a field of ``builtin_config`` says where a setting goes, and its
        ``key`` is that path joined by dots. A dotted key such as
        ``"weekdayBar.show"`` is a shorthand that is expanded here, at every
        level, as awtrix-linux refused a dotted key at the top with 422 and the
        key as ``field``. Dotted keys and nested mappings with the same prefix
        are merged, and a path that is given twice is refused. Settings that are
        left out keep their value, also those of an object: a partial
        ``weekdayBar`` changed only the members that it held, as seen on
        awtrix-linux. Nothing is checked against the settings of the app, which
        depend on the clock, so a wrong key is answered by the clock.

        The values: a ``bool`` for ``bool`` settings, a whole number or a text
        for a ``select`` as its ``options`` are, a list of lowercase day names
        for ``days``, and for a ``color`` a ``Color``, an ``Hsv``, a ``"#RRGGBB"``
        text or a number from 0 to 16777215. ``None`` is sent as ``null``, which
        only a color with ``nullable`` accepts: awtrix-linux answered 422 for
        another setting. Texts are sent as they are, never read as a color.
        awtrix-linux took ``"FF0000"`` and ``"#F00"`` as colors, matched the
        options of a ``select`` without regard to case and stored them in lower
        case, and kept each day once, in the order of the week. It refused a
        float, a number for a ``bool`` and a text for a number everywhere
        that was tried, so a float is refused here. For a color, it changed a
        number beyond 0 to 16777215 without a sign, for example 16777216 to 0
        and -1 to 0. A select refused such a number with 422. This method does
        not know the type of a setting, so a whole number beyond 0 to 16777215
        is refused for every setting. That is a known limit for a number that
        needs a wider range. A list of three numbers or with ``"HSV"`` is
        refused here too, as ``Color`` and ``Hsv`` say the same: use them.

        The change is for the global settings of the clock, which are not owned
        by the app. On awtrix-linux, it showed in the raw settings of the
        clock at once and was still there after the clock was restarted. The
        weekday bars of ``Time`` and ``Date`` were separate settings there, and
        a name that a pushed app also had could not be changed (404).
        It is all or nothing: if one setting is wrong, nothing is changed. The
        clock names the first wrong one in ``field`` of an ``InvalidValueError``,
        as ``weekdayBar.show``. An unknown setting was named before a wrong
        value there, whatever their order in the body, and the name of an
        unknown key inside an object came as ``weekdayBar.nope``. Repeating a
        change is harmless. A body of 16 levels of objects was answered with
        400 ``invalidJson``, while 15 levels were read.

        The answer is a ``ConfigWriteResult``. Its ``error`` is only filled for a
        script, which is not part of this method, and was ``None`` here, so
        ``raise_for_error`` does nothing for a built-in app. By the upstream
        description, a script is restarted after a change of its settings,
        which is not a risk for a built-in app, and is left to the methods for
        scripts.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, and for ``changes`` that are not a
        mapping, are empty (also in an object), hold a key that is not a
        non-empty text or has an empty part, a path twice, or a value that is
        none of the above. The name is checked first. The message names the
        key path and never a value. The mapping is not changed, and the body is
        made when the method is called.

        ``NotFoundError`` is raised for an app that is not there. The upstream
        description names 403 for the setup mode of the clock, which was not
        seen, and no 507 for this route, so one raises
        ``InsufficientStorageError`` as for any request.

        Nothing here was seen on a hardware clock.
        """
        return await self._client._send(update_builtin_config(name, changes))
