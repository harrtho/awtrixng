"""Tests for the pushed app model."""

from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import DrawPixel, Notification, Payload, PushedApp
from awtrixng._requests.apps import push_apps
from awtrixng.models.base import _wire_dump
from awtrixng.models.payload import _CONTENT_FIELDS
from awtrixng.models.pushed_app import _PUSHED_APP_CONTENT, _check_pushed_app_content

_OWN_FIELDS = {"lifetime_ms": "lifetimeMs", "lifetime_expiry": "lifetimeExpiry"}
# A pushed app of each kind of content that the clock showed as something.
_WITH_CONTENT: list[dict[str, Any]] = [
    {"text": "Hi"},
    {"text": " "},
    {"text": [{"text": "Hi"}]},
    {"icon": "1234"},
    {"icons": [{"icon": "1"}]},
    {"bar_chart": [1]},
    {"line_chart": [0]},
    {"progress": 0},
    {"draw": [DrawPixel(x=0, y=0)]},
    {"background_color": "#000000"},
    {"effect": "Fade"},
    {"overlay": "rain"},
]
# What the clock took and made a blank app of, which a request refuses.
_WITHOUT_CONTENT: list[dict[str, Any]] = [
    {},
    {"text": ""},
    {"text": []},
    {"icon": ""},
    {"icons": []},
    {"bar_chart": []},
    {"line_chart": []},
    {"draw": []},
    {"progress": -5},
    {"effect": ""},
    {"overlay": ""},
    {"text": "", "icon": "", "icons": [], "effect": ""},
    # What only says how an app is handled.
    {"duration_ms": 5000},
    {"repeat": 2},
    {"lifetime_ms": 5000},
    {"lifetime_expiry": "mark"},
    {"duration_ms": 1, "repeat": 1, "lifetime_ms": 1, "lifetime_expiry": "remove"},
]


def test_the_pushed_app_is_exported() -> None:
    assert "PushedApp" in awtrixng.__all__
    assert "LifetimeExpiry" in awtrixng.__all__


def test_the_pushed_app_is_a_payload() -> None:
    assert issubclass(PushedApp, Payload)
    assert not issubclass(Notification, PushedApp)


def test_wire_names() -> None:
    aliases = {name: field.alias for name, field in PushedApp.model_fields.items()}

    assert aliases == {
        **{name: field.alias for name, field in Payload.model_fields.items()},
        **_OWN_FIELDS,
    }


def test_the_lifetime_fields_come_last() -> None:
    assert list(PushedApp.model_fields) == [*Payload.model_fields, *_OWN_FIELDS]


def test_an_unset_pushed_app_sends_nothing() -> None:
    assert _wire_dump(PushedApp()) == {}


def test_the_lifetime_fields_are_sent_after_the_others() -> None:
    app = PushedApp(
        lifetime_expiry="mark", lifetime_ms=5000, text="Hi", duration_ms=3000
    )

    assert list(_wire_dump(app)) == [
        "text",
        "durationMs",
        "lifetimeMs",
        "lifetimeExpiry",
    ]


@pytest.mark.parametrize("expiry", ["remove", "mark"])
def test_an_expiry_is_sent_alone(expiry: str) -> None:
    app = PushedApp(lifetime_expiry=expiry)  # type: ignore[arg-type]

    assert _wire_dump(app) == {"lifetimeExpiry": expiry}


@pytest.mark.parametrize(
    "expiry", ["", "Mark", "MARK", "Remove", "keep", " mark", 1, True, b"mark", None]
)
def test_other_expiries_are_refused(expiry: object) -> None:
    with pytest.raises(ValidationError):
        PushedApp(lifetime_expiry=expiry)  # type: ignore[arg-type]
    app = PushedApp(lifetime_expiry="mark")
    with pytest.raises(ValidationError):
        app.lifetime_expiry = expiry  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        app.model_copy(update={"lifetime_expiry": expiry})
    assert _wire_dump(app) == {"lifetimeExpiry": "mark"}


@pytest.mark.parametrize("lifetime", [0, 1, 2000, 2**31, 2**32 + 2000, 2**63 - 1])
def test_lifetimes_are_sent(lifetime: int) -> None:
    assert _wire_dump(PushedApp(lifetime_ms=lifetime)) == {"lifetimeMs": lifetime}


def test_a_lifetime_above_the_range_of_64_bits_is_not_limited() -> None:
    assert _wire_dump(PushedApp(lifetime_ms=2**63)) == {"lifetimeMs": 2**63}


def test_a_lifetime_is_sent_as_milliseconds() -> None:
    app = PushedApp(lifetime_ms=timedelta(seconds=2, milliseconds=500))

    assert _wire_dump(app) == {"lifetimeMs": 2500}


@pytest.mark.parametrize("lifetime", [timedelta(0), timedelta(milliseconds=1)])
def test_a_timedelta_of_whole_milliseconds_is_taken(lifetime: timedelta) -> None:
    assert PushedApp(lifetime_ms=lifetime).lifetime_ms == (
        lifetime // timedelta(milliseconds=1)
    )


@pytest.mark.parametrize("lifetime", [-1, -(2**31), timedelta(milliseconds=-1)])
def test_negative_lifetimes_are_refused(lifetime: object) -> None:
    with pytest.raises(ValidationError, match="must not be negative"):
        PushedApp(lifetime_ms=lifetime)  # type: ignore[arg-type]
    app = PushedApp(lifetime_ms=3000)
    with pytest.raises(ValidationError):
        app.lifetime_ms = lifetime  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        app.model_copy(update={"lifetime_ms": lifetime})
    assert _wire_dump(app) == {"lifetimeMs": 3000}


@pytest.mark.parametrize(
    "lifetime",
    [True, False, 1.5, 2000.0, "2000", b"2000", [], None, timedelta(microseconds=1500)],
)
def test_lifetimes_that_are_no_whole_milliseconds_are_refused(
    lifetime: object,
) -> None:
    with pytest.raises(ValidationError):
        PushedApp(lifetime_ms=lifetime)  # type: ignore[arg-type]
    app = PushedApp(lifetime_ms=3000)
    with pytest.raises(ValidationError):
        app.lifetime_ms = lifetime  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        app.model_copy(update={"lifetime_ms": lifetime})
    assert _wire_dump(app) == {"lifetimeMs": 3000}


def test_a_lifetime_that_is_changed_in_place_cannot_be_sent() -> None:
    app = PushedApp(lifetime_ms=3000)
    app.__dict__["lifetime_ms"] = -1

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(app)


def test_a_lifetime_that_is_set_without_validation_cannot_be_sent() -> None:
    app = PushedApp.model_construct(lifetime_ms=-1)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(app)


def test_the_expiry_works_without_a_lifetime() -> None:
    app = PushedApp(text="Hi", lifetime_expiry="mark")

    assert _wire_dump(app) == {"text": "Hi", "lifetimeExpiry": "mark"}


@pytest.mark.parametrize(
    "fields",
    [
        {"text_blink_ms": 600, "text_fade_ms": 900},
        {"text": [{"text": "a"}], "text_color": "#fff"},
        {"background_color": "#fff", "effect": "Fade"},
    ],
)
def test_the_refusals_of_the_payload_still_apply(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PushedApp(**fields)
    with pytest.raises(ValidationError):
        PushedApp(lifetime_ms=5000, **fields)


def test_a_refusal_of_the_payload_applies_to_a_copy() -> None:
    app = PushedApp(text_blink_ms=600, lifetime_ms=5000)

    with pytest.raises(ValidationError):
        app.model_copy(update={"text_fade_ms": 900})
    assert app.model_copy(update={"text_blink_ms": 5}).lifetime_ms == 5000


@pytest.mark.parametrize(
    "name", ["name", "hold", "stack", "wakeup", "sound", "bogus_key", "lifetimeMs2"]
)
def test_fields_that_a_pushed_app_has_not_are_refused(name: str) -> None:
    extra: dict[str, Any] = {name: "x"}
    with pytest.raises(ValidationError):
        PushedApp(text="Hi", **extra)


@pytest.mark.parametrize("name", list(_OWN_FIELDS))
def test_a_notification_has_no_lifetime(name: str) -> None:
    extra: dict[str, Any] = {name: 1}
    assert name not in Notification.model_fields
    with pytest.raises(ValidationError):
        Notification(text="Hi", **extra)


@pytest.mark.parametrize("fields", _WITH_CONTENT)
def test_content_is_taken(fields: dict[str, Any]) -> None:
    _check_pushed_app_content(PushedApp(**fields))


@pytest.mark.parametrize("fields", _WITHOUT_CONTENT)
def test_an_app_without_content_is_refused(fields: dict[str, Any]) -> None:
    app = PushedApp(**fields)

    with pytest.raises(ValueError, match="something to show"):
        _check_pushed_app_content(app)


def test_a_negative_progress_is_refused() -> None:
    with pytest.raises(ValueError, match="something to show"):
        _check_pushed_app_content(PushedApp(progress=-1))


def test_a_progress_of_0_is_taken() -> None:
    _check_pushed_app_content(PushedApp(progress=0))


def test_a_list_with_only_a_negative_progress_is_refused() -> None:
    with pytest.raises(ValueError, match=r"app 0: .*something to show"):
        push_apps("stocks", [PushedApp(progress=-1)])


def test_the_fields_that_count_are_named() -> None:
    with pytest.raises(ValueError, match="text, icon, icons") as caught:
        _check_pushed_app_content(PushedApp())

    assert "sound" not in str(caught.value)
    assert "lifetime" not in str(caught.value)
    assert "line_chart, progress (0 or more), draw" in str(caught.value)


def test_the_check_of_the_content_is_repeatable() -> None:
    app = PushedApp(text="Hi", lifetime_ms=5000)

    _check_pushed_app_content(app)
    _check_pushed_app_content(app)
    assert app.model_copy().lifetime_ms == 5000
    assert app.model_copy() == app


def test_the_check_of_the_content_sees_a_change_after_building() -> None:
    app = PushedApp(text="Hi")
    app.text = ""

    with pytest.raises(ValueError, match="something to show"):
        _check_pushed_app_content(app)


def test_the_wire_names_build_a_pushed_app() -> None:
    app = PushedApp(text="Hi", lifetimeMs=5000, lifetimeExpiry="mark")  # type: ignore[call-arg]

    assert app == PushedApp(text="Hi", lifetime_ms=5000, lifetime_expiry="mark")
    assert _wire_dump(app) == {
        "text": "Hi",
        "lifetimeMs": 5000,
        "lifetimeExpiry": "mark",
    }


def test_the_content_of_a_pushed_app_is_that_of_the_payload() -> None:
    assert _PUSHED_APP_CONTENT is _CONTENT_FIELDS
