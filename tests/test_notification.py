"""Tests for the notification."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Notification, Payload, Sound, TextFragment
from awtrixng.models.base import _wire_dump
from awtrixng.models.notification import _check_notification_name

# The fields of the notification itself, as the Python name and the wire name.
_OWN = {
    "name": "name",
    "hold": "hold",
    "stack": "stack",
    "wakeup": "wakeup",
    "sound": "sound",
}
_SAMPLES: dict[str, Any] = {
    "name": "door",
    "hold": True,
    "stack": False,
    "wakeup": True,
    "sound": "ding",
}
_NOT_NULLABLE = [name for name in _OWN if name != "sound"]


def _build(**fields: Any) -> Notification:
    return Notification(**fields)


def test_it_is_exported_and_is_a_payload() -> None:
    assert "Notification" in awtrixng.__all__
    assert issubclass(Notification, Payload)


def test_the_own_fields_follow_those_of_the_payload() -> None:
    fields = list(Notification.model_fields)

    assert fields[: len(Payload.model_fields)] == list(Payload.model_fields)
    assert fields[len(Payload.model_fields) :] == list(_OWN)


def test_the_wire_names_are_those_of_the_table() -> None:
    wire = {name: field.alias for name, field in Notification.model_fields.items()}

    assert {name: wire[name] for name in _OWN} == _OWN


def test_there_are_no_fields_for_a_lifetime() -> None:
    assert "lifetime_ms" not in Notification.model_fields
    assert "lifetime_expiry" not in Notification.model_fields


@pytest.mark.parametrize("name", list(_OWN))
def test_each_field_alone_is_sent_under_its_wire_name(name: str) -> None:
    sent = _wire_dump(_build(**{name: _SAMPLES[name]}))

    assert sent == {_OWN[name]: _SAMPLES[name]}


def test_nothing_is_sent_for_an_empty_notification() -> None:
    assert _wire_dump(Notification()) == {}


def test_the_payload_fields_come_before_the_own_fields() -> None:
    notification = Notification(
        sound="ding",
        wakeup=True,
        stack=True,
        hold=True,
        name="door",
        duration_ms=5000,
        text="Door",
    )

    assert list(_wire_dump(notification)) == [
        "text",
        "durationMs",
        "name",
        "hold",
        "stack",
        "wakeup",
        "sound",
    ]


@pytest.mark.parametrize("flag", ["hold", "stack", "wakeup"])
@pytest.mark.parametrize("value", [True, False])
def test_a_flag_is_sent_as_given(flag: str, value: bool) -> None:
    assert _wire_dump(_build(**{flag: value})) == {flag: value}


@pytest.mark.parametrize("flag", ["hold", "stack", "wakeup"])
@pytest.mark.parametrize("value", [1, 0, "true", 1.0])
def test_a_flag_that_is_not_a_bool_is_refused(flag: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        _build(**{flag: value})


def test_a_hold_goes_with_a_duration_and_a_repeat() -> None:
    notification = Notification(hold=True, duration_ms=5000, repeat=2)

    assert _wire_dump(notification) == {"durationMs": 5000, "repeat": 2, "hold": True}


@pytest.mark.parametrize(
    "name",
    [
        *["door", "a b", "ä", "a%20b", "a?b", "a#b", "x" * 4096],
        *[" ", "  ", " ab ", " active", "a\tb", "a\x00b", "a\x01b"],
    ],
)
def test_a_name_is_sent_as_given(name: str) -> None:
    assert _wire_dump(Notification(name=name)) == {"name": name}


@pytest.mark.parametrize("name", ["Active", "ACTIVE", "active ", "my.active", ".a"])
def test_a_name_that_only_looks_like_active_is_allowed(name: str) -> None:
    assert _wire_dump(Notification(name=name)) == {"name": name}


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("", "must not be empty"),
        ("active", "reserved"),
        ("a/b", "slash"),
        ("/", "slash"),
        (".", "cannot be a name"),
        ("..", "cannot be a name"),
        ("a\nb", "line break"),
        ("\n", "line break"),
        ("a\rb", "line break"),
        ("ab\r\n", "line break"),
    ],
)
def test_a_name_that_cannot_be_dismissed_is_refused(name: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Notification(name=name)
    with pytest.raises(ValueError, match=message):
        _check_notification_name(name)


@pytest.mark.parametrize("name", [1, True, ["a"], b"a"])
def test_a_name_that_is_not_text_is_refused(name: Any) -> None:
    with pytest.raises(ValidationError):
        Notification(name=name)


def test_the_name_check_returns_the_name() -> None:
    assert _check_notification_name("door") == "door"


@pytest.mark.parametrize(
    ("sound", "sent"),
    [
        ("ding", "ding"),
        ("", ""),
        (None, None),
        (Sound.file("ding", loop=True), {"file": "ding", "loop": True}),
        (Sound.rtttl("a:d=4,o=5,b=100:c"), {"rtttl": "a:d=4,o=5,b=100:c"}),
        (Sound.track(3), {"track": 3}),
        (["a"], ["a"]),
        (("a", Sound.file("b")), ["a", {"file": "b"}]),
        (["a", "b", "c", "d"], ["a", "b", "c", "d"]),
    ],
)
def test_the_forms_of_a_sound_are_sent(sound: Any, sent: object) -> None:
    assert _wire_dump(Notification(sound=sound)) == {"sound": sent}


@pytest.mark.parametrize("sound", [[], ["a", "b", "c", "d", "e"], 5, {"file": "a"}])
def test_a_sound_of_a_wrong_form_is_refused(sound: Any) -> None:
    with pytest.raises(ValidationError):
        Notification(sound=sound)


@pytest.mark.parametrize("station", [Sound.station("jazz"), Sound.station(0)])
def test_a_lone_station_is_refused(station: Sound) -> None:
    with pytest.raises(ValidationError, match="station cannot be the sound"):
        Notification(sound=station)


def test_a_station_in_a_list_is_refused() -> None:
    with pytest.raises(ValidationError, match="not in a list"):
        Notification(sound=["a", Sound.station("jazz")])


def test_a_station_is_refused_by_assignment_and_copy() -> None:
    notification = Notification(sound="ding")

    with pytest.raises(ValidationError, match="station cannot be the sound"):
        notification.sound = Sound.station("jazz")
    with pytest.raises(ValidationError, match="station cannot be the sound"):
        notification.model_copy(update={"sound": Sound.station("jazz")})


def test_a_station_that_a_failed_assignment_left_is_not_sent() -> None:
    notification = Notification(sound="ding")
    with pytest.raises(ValidationError):
        notification.sound = Sound.station("jazz")

    # The value of a failed assignment stays, so building the request refuses it.
    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(notification)


def test_a_station_that_was_set_without_validation_is_refused_when_sent() -> None:
    notification = Notification.model_construct(sound=Sound.station("jazz"))

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(notification)


def test_a_sound_can_be_set_to_none_and_is_sent_as_null() -> None:
    notification = Notification(sound="ding")
    notification.sound = None

    assert _wire_dump(notification) == {"sound": None}
    assert _wire_dump(notification.model_copy(update={"sound": ""})) == {"sound": ""}


def test_the_sound_check_is_idempotent() -> None:
    notification = Notification(sound=Sound.file("ding"), name="door")

    assert notification.model_copy() == notification
    assert notification.model_copy(update={}) == notification
    assert _wire_dump(notification) == _wire_dump(notification)


@pytest.mark.parametrize("name", _NOT_NULLABLE)
def test_none_is_refused_by_the_constructor(name: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _build(**{name: None})


@pytest.mark.parametrize("name", _NOT_NULLABLE)
def test_none_is_refused_by_assignment_and_copy(name: str) -> None:
    notification = _build(**{name: _SAMPLES[name]})

    with pytest.raises(ValidationError, match="None is not allowed"):
        setattr(notification, name, None)
    with pytest.raises(ValidationError, match="None is not allowed"):
        notification.model_copy(update={name: None})
    assert getattr(notification, name) == _SAMPLES[name]


@pytest.mark.parametrize("key", ["lifetimeMs", "lifetimeExpiry"])
def test_a_lifetime_is_refused(key: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Notification.model_validate({key: 1000})


@pytest.mark.parametrize("name", ["lifetime_ms", "lifetime_expiry"])
def test_a_lifetime_is_refused_by_name(name: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _build(**{name: 1000})
    with pytest.raises(ValueError):
        Notification().model_copy(update={name: 1000})


def test_a_field_of_the_payload_is_sent_with_the_own_fields() -> None:
    notification = Notification(text="Door", text_color="#ff0000", hold=True)

    assert _wire_dump(notification) == {
        "text": "Door",
        "textColor": "#FF0000",
        "hold": True,
    }


def test_the_refusals_of_the_payload_hold_on_the_notification() -> None:
    with pytest.raises(ValidationError, match="text_blink_ms and text_fade_ms"):
        Notification(text_blink_ms=600, text_fade_ms=900)
    with pytest.raises(ValidationError, match="text_color has no effect"):
        Notification(text=[TextFragment(text="a")], text_color="#ff0000")
    with pytest.raises(ValidationError, match="background_color cannot be set"):
        Notification(background_color="#102030", effect="Plasma")


def test_the_refusals_of_the_payload_hold_by_assignment_and_copy() -> None:
    notification = Notification(text_blink_ms=600, name="door")

    with pytest.raises(ValidationError, match="text_blink_ms and text_fade_ms"):
        notification.text_fade_ms = 900
    with pytest.raises(ValidationError, match="text_blink_ms and text_fade_ms"):
        notification.model_copy(update={"text_fade_ms": 900})
    with pytest.raises(ValidationError, match="slash"):
        notification.name = "a/b"
    assert notification.name == "door"
