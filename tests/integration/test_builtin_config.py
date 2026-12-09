"""Tests of the settings of the built-in apps against awtrix-linux.

The settings of the built-in apps are the global settings of the clock, which
persist and which every test of this folder shares. So an autouse fixture takes
a snapshot of the settings of every built-in app before a test and of the raw
settings of the clock, removes the pushed apps and the switched-off apps, and
afterwards puts everything back with the library itself. It then fails the test
if the settings read back differ from the snapshot. The tests change the
settings of ``Time`` and ``Date``: switches, a select, colors, the weekday bars
and the weekend days. Nothing else, such as the brightness or the display, is
changed, and no test starts a script.

What the tests show about the clock is marked as observed on awtrix-linux, not
seen on a clock. Which built-in apps exist and which settings they offer depends
on the clock, so the tests of the fields name what awtrix-linux offered. A few
raw requests show what the clock does with what the library refuses to send
(floats, numbers beyond the range of a color, a dotted key at the top), and the
library's refusal is checked next to it.

The tests at the end read the typed settings of the clock with ``settings.get()``
and change them with ``settings.update()`` next to these settings, to show that
both views are the same data, in both directions. Their reads of the raw answer
are the ones above, so they are not repeated.

No test raises ``NotPersistedError``: the answer "applied, not saved yet" was not
seen on this route of awtrix-linux. The answer 403 of the setup mode is not
tested either, as the harness cannot put the program in that mode. The tests run
one after the other.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    BuiltinAppConfig,
    Color,
    Hsv,
    InvalidValueError,
    NotFoundError,
    PushedApp,
    Settings,
    SettingsUpdate,
    WeekdayBarUpdate,
)
from awtrixng._requests.base import Operation
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_BUILTIN = "/api/v1/apps/builtin"
_SETTINGS = "/api/v1/settings"
_NAMES = ("Time", "Date")


def _raw(method: str, path: str, body: object = None) -> Operation[Any]:
    """Return a request that the library does not build, answered as JSON."""
    return Operation(
        method=method,
        path=path,
        json_body=body,
        parse=lambda status, headers, content: json.loads(content),
    )


async def _raw_settings(clock: _Clock) -> dict[str, Any]:
    answer: dict[str, Any] = await resolve(clock._send(_raw("GET", _SETTINGS)))
    return answer


async def _raw_patch(clock: _Clock, name: str, body: object) -> dict[str, Any]:
    answer: dict[str, Any] = await resolve(
        clock._send(_raw("PATCH", f"{_BUILTIN}/{name}/config", body))
    )
    return answer


async def _config(clock: _Clock, name: str) -> BuiltinAppConfig:
    return await resolve(clock.apps.builtin_config(name))


async def _change(clock: _Clock, name: str, changes: dict[str, object]) -> None:
    result = await resolve(clock.apps.update_builtin_config(name, changes))
    assert result.ok is True
    assert result.name == name


async def _values(clock: _Clock, name: str) -> dict[str, Any]:
    return {f.key: f.value for f in (await _config(clock, name)).fields}


async def _built_in_names(clock: _Clock) -> list[str]:
    return [
        e.name
        for e in await resolve(clock.apps.list())
        if e.origin == "builtin" and e.config
    ]


async def _remove_pushed_and_switched_off(clock: _Clock) -> None:
    for entry in await resolve(clock.apps.list()):
        if entry.origin == "pushed":
            await resolve(clock.apps.delete(entry.name))
    await resolve(clock.apps.set_order([], []))


async def _write_back(clock: _Clock, snapshot: BuiltinAppConfig) -> None:
    changes = {f.key: f.value for f in snapshot.fields}
    if changes:
        await resolve(clock.apps.update_builtin_config(snapshot.name, changes))


@pytest.fixture(autouse=True)
async def _settings_restored(clock: _Clock) -> AsyncIterator[None]:
    """Put the settings back after a test, and fail if they are not back.

    Before a test, the pushed apps are deleted, and the order and the switched-off
    apps are forced to the default with ``set_order([], [])``, which is also done
    afterwards. The settings of every built-in app and the raw settings are
    snapshotted in between. Afterwards each snapshot is written back with the
    library, independently of the others, and the settings that are read must
    equal the snapshots. This heals what a test leaves behind and checks that
    the restore took effect. It does not find out which test left something.
    """
    await _remove_pushed_and_switched_off(clock)
    names = await _built_in_names(clock)
    snapshots = [await _config(clock, name) for name in names]
    raw = await _raw_settings(clock)
    yield
    failures: list[Exception] = []
    for step in (
        _remove_pushed_and_switched_off(clock),
        *(_write_back(clock, snapshot) for snapshot in snapshots),
    ):
        try:
            await step
        except Exception as error:  # noqa: BLE001
            failures.append(error)
    if failures:
        raise ExceptionGroup("the settings could not be restored", failures)
    for snapshot in snapshots:
        assert await _config(clock, snapshot.name) == snapshot
    assert await _raw_settings(clock) == raw


async def test_the_clock_offers_the_settings_of_time_and_date(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: the settings depend on the
    # clock and its profile.
    time = await _config(clock, "Time")
    date = await _config(clock, "Date")

    assert {f.key: f.type for f in time.fields} == {
        "timeMode": "select",
        "time24h": "bool",
        "timeLeadingZero": "bool",
        "timeShowSeconds": "bool",
        "timeShowAmPm": "bool",
        "timeSeparatorMode": "select",
        "timeColor": "color",
        "calendarHeaderColor": "color",
        "calendarTextColor": "color",
        "calendarBodyColor": "color",
        "weekdayBar.show": "bool",
        "weekdayBar.startOnMonday": "bool",
        "weekdayBar.weekendDays": "days",
        "weekdayBar.activeColor": "color",
        "weekdayBar.inactiveColor": "color",
        "weekdayBar.weekendActiveColor": "color",
        "weekdayBar.weekendInactiveColor": "color",
    }
    assert {f.key: f.type for f in date.fields} == {
        "dateOrder": "select",
        "dateSeparator": "select",
        "dateYearMode": "select",
        "dateShowWeekday": "bool",
        "dateMonthNames": "bool",
        "dateColor": "color",
        "weekdayBar.show": "bool",
        "weekdayBar.startOnMonday": "bool",
        "weekdayBar.weekendDays": "days",
        "weekdayBar.activeColor": "color",
        "weekdayBar.inactiveColor": "color",
        "weekdayBar.weekendActiveColor": "color",
        "weekdayBar.weekendInactiveColor": "color",
    }
    assert time.name == "Time"
    assert date.name == "Date"
    assert time.warnings == []
    assert date.warnings == []


async def test_no_answer_has_a_field_the_library_does_not_know(clock: _Clock) -> None:
    configs = [await _config(clock, name) for name in _NAMES]

    assert all(config.fields for config in configs)
    assert unknown_fields(configs) == []


async def test_the_fields_describe_where_a_setting_goes(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    time = await _config(clock, "Time")

    for field in time.fields:
        assert field.path
        assert ".".join(field.path) == field.key
    assert time.field("weekdayBar.weekendDays").path == ["weekdayBar", "weekendDays"]
    assert time.field("timeMode").options == [0, 1, 2, 3, 4, 5, 6]
    assert time.field("timeSeparatorMode").options == ["steady", "blink", "pulse"]
    assert time.field("timeColor").nullable is True
    assert time.field("calendarHeaderColor").nullable is None
    with pytest.raises(KeyError):
        time.field("dateColor")


async def test_the_values_keep_their_json_types(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    time = await _config(clock, "Time")

    for field in time.fields:
        for value in (field.default, field.value):
            if field.type == "bool":
                assert isinstance(value, bool)
            elif field.type == "days":
                assert isinstance(value, list)
                assert all(isinstance(day, str) for day in value)
            elif field.type == "select":
                assert field.options is not None
                assert value in field.options
                assert type(value) is type(field.options[0])
            elif field.nullable:
                assert value is None or type(value) is int
            else:
                assert type(value) is int
                assert 0 <= value <= 0xFFFFFF
    header = time.field("calendarHeaderColor")
    assert header.default_as_color() == Color.from_int(header.default)  # type: ignore[arg-type]
    assert header.value_as_color() == Color.from_int(header.value)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["Temperature", "Humidity", "Battery", "Nope"])
async def test_an_app_that_is_not_there_has_no_settings(
    clock: _Clock, name: str
) -> None:
    # Observed on awtrix-linux, not seen on a clock: it has no sensors, so the
    # apps that show them are missing.
    with pytest.raises(NotFoundError) as error:
        await resolve(clock.apps.builtin_config(name))
    assert error.value.status == 404
    with pytest.raises(NotFoundError):
        await resolve(clock.apps.update_builtin_config(name, {"time24h": False}))


async def test_names_are_case_sensitive(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    with pytest.raises(NotFoundError):
        await resolve(clock.apps.builtin_config("time"))


async def test_a_switch_is_changed(clock: _Clock) -> None:
    await _change(clock, "Time", {"time24h": True})
    result = await resolve(clock.apps.update_builtin_config("Time", {"time24h": False}))

    assert result.ok is True
    assert result.name == "Time"
    assert result.error is None
    result.raise_for_error()
    assert (await _config(clock, "Time")).field("time24h").value is False


async def test_a_select_is_changed_by_number_and_by_name(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: the options are its own.
    await _change(clock, "Time", {"timeMode": 3, "timeSeparatorMode": "blink"})

    values = await _values(clock, "Time")
    assert values["timeMode"] == 3
    assert values["timeSeparatorMode"] == "blink"


async def test_a_select_ignores_the_case_of_its_name(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: stored in lower case.
    await _change(clock, "Time", {"timeSeparatorMode": "BLINK"})

    assert (await _values(clock, "Time"))["timeSeparatorMode"] == "blink"


async def test_colors_are_changed_in_every_form(clock: _Clock) -> None:
    await _change(
        clock,
        "Time",
        {
            "calendarHeaderColor": Color(0, 170, 85),
            "calendarTextColor": "#102030",
            "calendarBodyColor": Hsv(120, 100, 50),
            "weekdayBar.activeColor": 0x123456,
        },
    )

    time = await _config(clock, "Time")
    assert time.field("calendarHeaderColor").value_as_color() == Color(0, 170, 85)
    assert time.field("calendarTextColor").value_as_color() == Color(16, 32, 48)
    assert time.field("calendarBodyColor").value_as_color() == Color(0, 128, 0)
    assert time.field("weekdayBar.activeColor").value == 0x123456


@pytest.mark.parametrize("text", ["FF0000", "#F00", "#ff0000"])
async def test_the_clock_reads_other_color_texts(clock: _Clock, text: str) -> None:
    # Observed on awtrix-linux, not seen on a clock. The library sends a text as
    # it is, and the clock reads it.
    await _change(clock, "Time", {"calendarTextColor": text})

    field = (await _config(clock, "Time")).field("calendarTextColor")
    assert field.value_as_color() == Color(255, 0, 0)


async def test_a_nullable_color_can_be_set_and_cleared(clock: _Clock) -> None:
    await _change(clock, "Time", {"timeColor": Color(0, 255, 0)})
    assert (await _config(clock, "Time")).field("timeColor").value == 0x00FF00

    await _change(clock, "Time", {"timeColor": None})

    field = (await _config(clock, "Time")).field("timeColor")
    assert field.value is None
    assert field.value_as_color() is None


async def test_a_color_that_is_not_nullable_refuses_null(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await resolve(
            clock.apps.update_builtin_config("Time", {"calendarHeaderColor": None})
        )

    assert error.value.status == 422
    assert error.value.field == "calendarHeaderColor"
    assert await _config(clock, "Time") == before


async def test_a_dotted_key_changes_a_setting_in_an_object(clock: _Clock) -> None:
    before = await _values(clock, "Time")

    await _change(clock, "Time", {"weekdayBar.show": not before["weekdayBar.show"]})

    values = await _values(clock, "Time")
    assert values["weekdayBar.show"] is (not before["weekdayBar.show"])
    assert values["weekdayBar.startOnMonday"] == before["weekdayBar.startOnMonday"]


async def test_a_nested_object_changes_several_settings(clock: _Clock) -> None:
    await _change(
        clock,
        "Time",
        {"weekdayBar": {"show": False, "startOnMonday": False}, "time24h": False},
    )

    values = await _values(clock, "Time")
    assert values["weekdayBar.show"] is False
    assert values["weekdayBar.startOnMonday"] is False
    assert values["time24h"] is False


async def test_a_partial_weekday_bar_keeps_the_other_members(clock: _Clock) -> None:
    before = await _values(clock, "Time")

    await _change(clock, "Time", {"weekdayBar": {"activeColor": Color(255, 0, 0)}})
    await _change(clock, "Time", {"weekdayBar.startOnMonday": False})

    after = await _values(clock, "Time")
    assert after["weekdayBar.activeColor"] == 0xFF0000
    assert after["weekdayBar.startOnMonday"] is False
    untouched = {"weekdayBar.activeColor", "weekdayBar.startOnMonday"}
    assert {k: v for k, v in after.items() if k not in untouched} == {
        k: v for k, v in before.items() if k not in untouched
    }


async def test_time_and_date_have_weekday_bars_of_their_own(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await _change(clock, "Time", {"weekdayBar.show": True, "weekdayBar.activeColor": 1})
    await _change(clock, "Date", {"weekdayBar.show": True, "weekdayBar.activeColor": 1})

    await _change(clock, "Time", {"weekdayBar.show": False})
    assert (await _values(clock, "Time"))["weekdayBar.show"] is False
    assert (await _values(clock, "Date"))["weekdayBar.show"] is True

    await _change(clock, "Date", {"weekdayBar.activeColor": 0x123456})

    assert (await _values(clock, "Date"))["weekdayBar.activeColor"] == 0x123456
    assert (await _values(clock, "Time"))["weekdayBar.activeColor"] == 1


async def test_the_weekend_days_are_changed(clock: _Clock) -> None:
    key = "weekdayBar.weekendDays"

    await _change(clock, "Time", {key: ["saturday"]})
    assert (await _values(clock, "Time"))[key] == ["saturday"]

    await _change(clock, "Time", {key: []})
    assert (await _values(clock, "Time"))[key] == []


async def test_the_weekend_days_are_kept_once_in_the_order_of_the_week(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    key = "weekdayBar.weekendDays"

    await _change(clock, "Time", {key: ["monday", "sunday", "friday", "friday"]})

    assert (await _values(clock, "Time"))[key] == ["sunday", "monday", "friday"]


async def test_the_settings_of_date_are_changed(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: the options are its own.
    await _change(
        clock,
        "Date",
        {
            "dateOrder": "yearMonthDay",
            "dateShowWeekday": True,
            "dateColor": Color(1, 2, 3),
        },
    )

    values = await _values(clock, "Date")
    assert values["dateOrder"] == "yearMonthDay"
    assert values["dateShowWeekday"] is True
    assert values["dateColor"] == 0x010203


_BAD = [
    ({"time24h": "yes"}, "time24h"),
    ({"timeMode": 7}, "timeMode"),
    ({"timeSeparatorMode": "nope"}, "timeSeparatorMode"),
    ({"calendarHeaderColor": "red"}, "calendarHeaderColor"),
    ({"weekdayBar": {"show": 1}}, "weekdayBar.show"),
    ({"weekdayBar.weekendDays": ["funday"]}, "weekdayBar.weekendDays"),
]


@pytest.mark.parametrize(("bad", "field"), _BAD)
async def test_one_wrong_setting_changes_nothing(
    clock: _Clock, bad: dict[str, object], field: str
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await resolve(
            clock.apps.update_builtin_config(
                "Time", {"timeShowSeconds": True, "timeLeadingZero": False, **bad}
            )
        )

    assert error.value.status == 422
    assert error.value.field == field
    assert await _config(clock, "Time") == before


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"nope": True}, "nope"),
        ({"weekdayBar": {"nope": True}}, "weekdayBar.nope"),
        ({"weekdayBar.nope": True}, "weekdayBar.nope"),
        ({"dateColor": Color(1, 2, 3)}, "dateColor"),
    ],
)
async def test_an_unknown_setting_is_refused_with_its_name(
    clock: _Clock, changes: dict[str, object], field: str
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await resolve(
            clock.apps.update_builtin_config("Time", {"time24h": False, **changes})
        )

    assert error.value.status == 422
    assert error.value.field == field
    assert await _config(clock, "Time") == before


async def test_the_clock_names_an_unknown_setting_before_a_wrong_value(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    with pytest.raises(InvalidValueError) as error:
        await resolve(
            clock.apps.update_builtin_config("Time", {"time24h": "x", "nope": 1})
        )

    assert error.value.field == "nope"


async def test_a_snapshot_is_written_back_as_it_is(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock, with its own options for
    # timeMode and dateOrder.
    snapshots = [await _config(clock, name) for name in _NAMES]
    await _change(clock, "Time", {"timeColor": Color(0, 255, 0)})
    await _change(
        clock,
        "Time",
        {
            "time24h": False,
            "timeMode": 4,
            "weekdayBar": {"weekendDays": ["monday"], "show": False},
        },
    )
    await _change(clock, "Date", {"dateColor": 0x654321, "dateOrder": "monthDayYear"})
    assert await _config(clock, "Time") != snapshots[0]
    assert await _config(clock, "Date") != snapshots[1]

    for snapshot in snapshots:
        await _write_back(clock, snapshot)

    assert [await _config(clock, name) for name in _NAMES] == snapshots


async def test_a_switched_off_app_can_be_configured(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await resolve(clock.apps.set_enabled("Time", False))
    entries = {e.name: e for e in await resolve(clock.apps.list())}
    assert entries["Time"].enabled is False

    await _change(clock, "Time", {"time24h": False})

    assert (await _config(clock, "Time")).field("time24h").value is False
    await resolve(clock.apps.set_enabled("Time", True))
    assert (await _config(clock, "Time")).field("time24h").value is False


async def test_a_pushed_app_of_the_name_hides_the_settings(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await resolve(clock.apps.push("Time", PushedApp(text="a")))

    with pytest.raises(NotFoundError):
        await resolve(clock.apps.builtin_config("Time"))
    with pytest.raises(NotFoundError):
        await resolve(clock.apps.update_builtin_config("Time", {"time24h": False}))
    assert (await _config(clock, "Date")).name == "Date"

    await resolve(clock.apps.delete("Time"))

    assert (await _config(clock, "Time")).name == "Time"


async def test_reading_the_settings_leaves_the_list_of_apps_as_it_was(
    clock: _Clock,
) -> None:
    before = await resolve(clock.apps.list())

    await _config(clock, "Time")
    await _config(clock, "Date")

    assert await resolve(clock.apps.list()) == before


async def test_a_change_shows_in_the_raw_settings_of_the_clock(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: the settings are global,
    # and the bar of Time is "weekdayBar" there, the one of Date "dateWeekdayBar".
    before = await _raw_settings(clock)

    await _change(
        clock,
        "Time",
        {
            "time24h": False,
            "timeColor": Color(0x44, 0x55, 0x66),
            "weekdayBar.show": False,
        },
    )
    await _change(clock, "Date", {"dateColor": Color(0x65, 0x43, 0x21)})

    raw = await _raw_settings(clock)
    assert raw["time24h"] is False
    assert raw["timeColor"] == "#445566"
    assert raw["dateColor"] == "#654321"
    assert raw["weekdayBar"]["show"] is False
    assert raw["dateWeekdayBar"] == before["dateWeekdayBar"]


async def test_the_clock_refuses_a_dotted_key_at_the_top(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: why the library expands it.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await _raw_patch(clock, "Time", {"weekdayBar.show": False})

    assert error.value.status == 422
    assert error.value.field == "weekdayBar.show"
    assert await _config(clock, "Time") == before


async def test_the_clock_accepts_empty_changes_that_the_library_refuses(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _config(clock, "Time")

    assert await _raw_patch(clock, "Time", {}) == {
        "ok": True,
        "name": "Time",
        "error": None,
    }

    assert await _config(clock, "Time") == before
    with pytest.raises(ValueError, match="at least one setting"):
        await resolve(clock.apps.update_builtin_config("Time", {}))


@pytest.mark.parametrize(
    ("key", "value"),
    [("timeMode", 1.0), ("calendarHeaderColor", 1.5), ("timeColor", 255.0)],
)
async def test_the_clock_refuses_a_float_and_the_library_does_not_send_one(
    clock: _Clock, key: str, value: float
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await _raw_patch(clock, "Time", {key: value})

    assert error.value.status == 422
    assert error.value.field == key
    assert await _config(clock, "Time") == before
    with pytest.raises(ValueError, match=key):
        await resolve(clock.apps.update_builtin_config("Time", {key: value}))


@pytest.mark.parametrize(
    ("number", "read_back"),
    [(0x1000000, 0), (-1, 0), (2**32 + 5, 5)],
)
async def test_the_clock_alters_a_color_beyond_its_range_and_the_library_refuses_it(
    clock: _Clock, number: int, read_back: int
) -> None:
    # Observed on awtrix-linux, not seen on a clock: the answer is 200, and the
    # color that is stored is not the one that was sent.
    key = "calendarHeaderColor"
    before = (await _values(clock, "Time"))[key]
    known = Color(255, 0, 0)
    await _change(clock, "Time", {key: known})

    assert (await _raw_patch(clock, "Time", {key: number}))["ok"] is True

    assert (await _values(clock, "Time"))[key] == read_back
    await _change(clock, "Time", {key: known})
    with pytest.raises(ValueError, match=key):
        await resolve(clock.apps.update_builtin_config("Time", {key: number}))
    assert (await _values(clock, "Time"))[key] == 0xFF0000
    await _change(clock, "Time", {key: before})


async def test_the_clock_refuses_a_select_number_that_the_library_also_refuses(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock. The clock answers 422 "out
    # of range" for -1, which is what this test asserts, and the library refuses
    # -1 and 16777216 before sending, as it refuses every number beyond 0 to
    # 16777215 for a setting of any type. A number such as 7 reaches the clock,
    # which also answered 422 "out of range" for it; the test of the wrong
    # settings asserts only the field for it.
    before = await _config(clock, "Time")

    with pytest.raises(InvalidValueError) as error:
        await _raw_patch(clock, "Time", {"timeMode": -1})

    assert error.value.status == 422
    assert error.value.field == "timeMode"
    assert error.value.message is not None
    assert "out of range" in error.value.message
    assert await _config(clock, "Time") == before
    for number in (-1, 16777216):
        with pytest.raises(ValueError, match="timeMode"):
            await resolve(
                clock.apps.update_builtin_config("Time", {"timeMode": number})
            )


async def _settings(clock: _Clock) -> Settings:
    return await resolve(clock.settings.get())


async def test_a_change_of_a_built_in_app_shows_in_the_typed_settings(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _settings(clock)
    assert before.time_24h is not None
    assert before.time_show_seconds is not None
    flipped24 = not before.time_24h
    flipped_seconds = not before.time_show_seconds

    await _change(
        clock, "Time", {"time24h": flipped24, "timeShowSeconds": flipped_seconds}
    )

    after = await _settings(clock)
    assert after.time_24h is flipped24
    assert after.time_show_seconds is flipped_seconds
    assert after.time_leading_zero is before.time_leading_zero


async def test_a_color_is_the_same_in_both_views(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await _change(clock, "Time", {"calendarHeaderColor": "#123456"})
    await _change(clock, "Date", {"dateColor": Color(0xAB, 0xCD, 0xEF)})

    settings = await _settings(clock)
    config = await _config(clock, "Time")

    assert settings.calendar_header_color == Color(0x12, 0x34, 0x56)
    assert (
        config.field("calendarHeaderColor").value_as_color()
        == settings.calendar_header_color
    )
    assert settings.date_color == Color(0xAB, 0xCD, 0xEF)
    assert (await _config(clock, "Date")).field(
        "dateColor"
    ).value_as_color() == settings.date_color


async def test_a_nullable_color_that_is_cleared_is_set_and_none(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await _change(clock, "Time", {"timeColor": Color(1, 2, 3)})
    assert (await _settings(clock)).time_color == Color(1, 2, 3)

    await _change(clock, "Time", {"timeColor": None})

    settings = await _settings(clock)
    assert settings.time_color is None
    assert "time_color" in settings.model_fields_set


async def test_the_weekday_bars_of_time_and_date_stay_apart_in_the_typed_settings(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: "weekdayBar" is the bar of
    # Time and "dateWeekdayBar" the one of Date.
    # Both bars are shown from the default state, so only Time's changes first.
    before = await _settings(clock)
    assert before.weekday_bar is not None
    assert before.date_weekday_bar is not None
    assert before.weekday_bar.show is True
    assert before.date_weekday_bar.show is True

    await _change(clock, "Time", {"weekdayBar.show": False})
    settings = await _settings(clock)
    assert settings.weekday_bar is not None
    assert settings.date_weekday_bar is not None
    assert settings.weekday_bar.show is False
    assert settings.date_weekday_bar.show is True

    await _change(
        clock,
        "Date",
        {"weekdayBar.weekendDays": ["monday", "friday"], "weekdayBar.activeColor": 5},
    )
    settings = await _settings(clock)
    assert settings.weekday_bar is not None
    assert settings.date_weekday_bar is not None
    assert settings.date_weekday_bar.weekend_days == ["monday", "friday"]
    assert settings.date_weekday_bar.active_color == Color(0, 0, 5)
    assert settings.weekday_bar.weekend_days != ["monday", "friday"]
    assert settings.weekday_bar.active_color != Color(0, 0, 5)


async def test_both_views_agree_for_every_setting_of_every_built_in_app(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: every setting that the
    # built-in apps list is a key of the settings, at the top or in the bar of
    # the app, with the same value.
    settings = await _settings(clock)
    names = {
        (field.validation_alias or field.alias): name
        for name, field in Settings.model_fields.items()
    }
    bars = {"Time": settings.weekday_bar, "Date": settings.date_weekday_bar}
    compared = 0
    for app in await _built_in_names(clock):
        config = await _config(clock, app)
        for field in config.fields:
            if len(field.path) == 1:
                holder: Any = settings
                attribute = names[field.path[0]]
            else:
                assert len(field.path) == 2
                assert field.path[0] == "weekdayBar"
                holder = bars[app]
                assert holder is not None
                attribute = "".join(
                    ("_" + c.lower() if c.isupper() else c) for c in field.path[1]
                )
            typed = getattr(holder, attribute)
            if field.type == "color":
                assert typed == field.value_as_color(), (app, field.key)
            else:
                assert typed == field.value, (app, field.key)
                assert type(typed) is type(field.value), (app, field.key)
            compared += 1
    # Time listed 17 settings and Date 13 on awtrix-linux, so 30 are compared.
    # The number keeps the loop from passing without comparing anything.
    assert compared == 30


async def test_a_change_with_settings_update_shows_in_the_built_in_apps(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    before = await _settings(clock)
    assert before.time_24h is not None
    assert before.date_show_weekday is not None
    flipped24 = not before.time_24h
    flipped_weekday = not before.date_show_weekday

    answer = await resolve(
        clock.settings.update(
            SettingsUpdate(
                time_24h=flipped24,
                date_show_weekday=flipped_weekday,
                calendar_header_color="#123456",
                date_order="yearMonthDay",
            )
        )
    )

    time = await _values(clock, "Time")
    date = await _values(clock, "Date")
    assert time["time24h"] is flipped24
    assert time["calendarHeaderColor"] == 0x123456
    assert date["dateShowWeekday"] is flipped_weekday
    assert date["dateOrder"] == "yearMonthDay"
    assert answer.time_24h is flipped24
    assert answer.date_order == "yearMonthDay"


async def test_a_weekday_bar_changed_with_settings_update_shows_in_the_built_in_apps(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: the Date app changed with
    # the Time app, as weekday_bar sets the bar of both there.
    await resolve(
        clock.settings.update(
            SettingsUpdate(
                weekday_bar=WeekdayBarUpdate(
                    weekend_days=["monday"], weekend_active_color="#0a0b0c"
                )
            )
        )
    )

    for name in _NAMES:
        values = await _values(clock, name)
        assert values["weekdayBar.weekendDays"] == ["monday"], name
        assert values["weekdayBar.weekendActiveColor"] == 0x0A0B0C, name


async def test_a_date_bar_changed_with_settings_update_leaves_the_time_bar(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    time_before = await _values(clock, "Time")

    await resolve(
        clock.settings.update(
            SettingsUpdate(date_weekday_bar=WeekdayBarUpdate(inactive_color="#010203"))
        )
    )

    assert (await _values(clock, "Date"))["weekdayBar.inactiveColor"] == 0x010203
    assert await _values(clock, "Time") == time_before


async def test_settings_read_after_a_built_in_change_are_sent_back_unchanged(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock.
    await _change(clock, "Time", {"timeColor": Color(1, 2, 3), "timeMode": 2})
    before = await _raw_settings(clock)

    update = (await _settings(clock)).to_update()
    await resolve(clock.settings.update(update))

    assert await _raw_settings(clock) == before
    assert (await _values(clock, "Time"))["timeColor"] == 0x010203
