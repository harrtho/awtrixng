"""Tests for the Sound model."""

import copy
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import RequestModel, Sound, SoundInput
from awtrixng.models.base import _wire_dump
from awtrixng.models.sound import _holds_station


class _Holder(RequestModel):
    sound: Sound


class _Input(RequestModel):
    # The place of a notification, which has no field for a sound yet.
    sound: SoundInput | None = None


def test_types_are_exported() -> None:
    assert {"Sound", "SoundInput", "SoundKind"} <= set(awtrixng.__all__)


@pytest.mark.parametrize(
    ("sound", "sent"),
    [
        (Sound.file("ding"), {"file": "ding"}),
        (Sound.file("Script/name"), {"file": "Script/name"}),
        (Sound.rtttl("a:d=4,o=5,b=100:c"), {"rtttl": "a:d=4,o=5,b=100:c"}),
        (Sound.song("text"), {"song": "text"}),
        (Sound.speech("hello"), {"speech": "hello"}),
        (Sound.track(7), {"track": 7}),
        (Sound.station("jazz"), {"station": "jazz"}),
        (Sound.station(0), {"station": 0}),
    ],
)
def test_every_kind_is_sent_as_its_own_key(
    sound: Sound, sent: dict[str, object]
) -> None:
    assert sound.model_dump() == sent
    assert sound.model_dump(mode="json", by_alias=True, exclude_unset=True) == sent


@pytest.mark.parametrize("loop", [True, False])
def test_loop_is_sent_when_it_is_set(loop: bool) -> None:
    assert Sound.file("ding", loop=loop).model_dump() == {"file": "ding", "loop": loop}
    assert Sound.track(3, loop=loop).model_dump() == {"track": 3, "loop": loop}


def test_loop_is_left_out_when_it_is_not_set() -> None:
    assert "loop" not in Sound.rtttl("a").model_dump()
    assert "loop" not in Sound.speech("a", loop=None).model_dump()


def test_loop_is_refused_as_none_for_the_constructor() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        Sound(kind="file", value="a", loop=None)


def test_a_station_has_no_loop() -> None:
    with pytest.raises(TypeError):
        Sound.station("jazz", loop=True)  # type: ignore[call-arg]


def test_the_constructor_builds_the_same_sound() -> None:
    assert Sound(kind="song", value="x", loop=True) == Sound.song("x", loop=True)


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("track", "3"),
        ("track", 3.5),
        ("track", True),
        ("file", 3),
        ("rtttl", 3),
        ("song", 3),
        ("speech", 3),
        ("station", True),
        ("station", 1.5),
        ("station", None),
        ("file", None),
        ("file", b"a"),
        ("file", ["a"]),
    ],
)
def test_a_value_of_the_wrong_type_is_refused(kind: Any, value: Any) -> None:
    with pytest.raises(ValidationError):
        Sound(kind=kind, value=value)


@pytest.mark.parametrize("loop", [1, "true", 0])
def test_loop_must_be_a_bool(loop: Any) -> None:
    with pytest.raises(ValidationError):
        Sound(kind="file", value="a", loop=loop)


@pytest.mark.parametrize("kind", ["nextBar", "FILE", "", "mp3", None])
def test_an_unknown_kind_is_refused(kind: Any) -> None:
    with pytest.raises(ValidationError):
        Sound(kind=kind, value="a")


def test_other_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        Sound(kind="file", value="a", nextBar=True)  # type: ignore[call-arg]


def test_what_the_clock_checks_is_not_checked() -> None:
    # Names, lengths and ranges are answered by the clock, not silently.
    assert Sound.file("").model_dump() == {"file": ""}
    assert Sound.file("a b" * 20).value == "a b" * 20
    assert Sound.rtttl("a" * 513).value == "a" * 513
    assert Sound.speech("").value == ""
    assert Sound.track(0).value == 0
    assert Sound.track(4294967297).value == 4294967297
    assert Sound.station(-1).value == -1
    assert Sound.station("jazz").loop is None


def test_the_sound_is_immutable() -> None:
    sound = Sound.file("a")

    with pytest.raises(ValidationError):
        sound.value = "b"  # type: ignore[misc]
    assert sound.value == "a"


def test_the_sound_can_be_hashed_and_compared() -> None:
    assert Sound.file("a") == Sound.file("a")
    assert Sound.file("a") != Sound.file("a", loop=False)
    assert Sound.track(1) != Sound.station(1)
    assert len({Sound.file("a"), Sound.file("a"), Sound.speech("a")}) == 2


def test_a_copy_is_made_from_the_fields() -> None:
    sound = Sound.song("x", loop=True)

    assert copy.deepcopy(sound) == sound
    assert copy.copy(sound) == sound
    assert sound.model_copy() == sound
    assert sound.model_copy(update={"loop": False}) == Sound.song("x", loop=False)
    with pytest.raises(ValidationError):
        sound.model_copy(update={"kind": "track"})


def test_a_dump_is_what_is_sent_and_is_not_read_back() -> None:
    dumped = Sound.file("a").model_dump()

    with pytest.raises(ValidationError):
        Sound.model_validate(dumped)


def test_a_sound_in_a_model_is_sent_as_its_object() -> None:
    sound = Sound.rtttl("a", loop=True)

    assert _wire_dump(_Holder(sound=sound)) == {"sound": {"rtttl": "a", "loop": True}}


def test_a_sound_that_was_built_wrongly_is_caught_when_it_is_sent() -> None:
    bad = Sound.model_construct(kind="track", value="x")

    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(_Holder.model_construct(sound=bad))


def test_the_input_is_not_shown_in_an_error() -> None:
    with pytest.raises(ValidationError) as error:
        Sound(kind="file", value=12345)

    assert "12345" not in str(error.value)


def test_a_str_is_sent_as_it_is() -> None:
    for name in ["ding", "Script/name", "http://x/y.mp3", "", "a b"]:
        assert _wire_dump(_Input(sound=name)) == {"sound": name}


def test_a_sound_is_sent_as_its_object() -> None:
    assert _wire_dump(_Input(sound=Sound.rtttl("a", loop=True))) == {
        "sound": {"rtttl": "a", "loop": True}
    }
    assert _wire_dump(_Input(sound=Sound.station("jazz"))) == {
        "sound": {"station": "jazz"}
    }


@pytest.mark.parametrize("kind", [list, tuple])
def test_a_list_of_sounds_is_sent_as_a_list(kind: Any) -> None:
    sounds = kind(["ding", Sound.track(2), Sound.file("b", loop=False)])

    assert _wire_dump(_Input(sound=sounds)) == {
        "sound": ["ding", {"track": 2}, {"file": "b", "loop": False}]
    }


def test_a_list_of_one_stays_a_list() -> None:
    assert _wire_dump(_Input(sound=["ding"])) == {"sound": ["ding"]}
    assert _wire_dump(_Input(sound=(Sound.file("a"),))) == {"sound": [{"file": "a"}]}


def test_up_to_four_entries_are_valid() -> None:
    assert len(_Input(sound=["a", "b", "c", "d"]).sound) == 4  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "value",
    [
        [],
        (),
        ["a", "b", "c", "d", "e"],
        [["a"]],
        [None],
        [5],
        [{"file": "a"}],
        [b"a"],
        [Sound.station("x")],
        ["a", Sound.station(1)],
        None,
        5,
        True,
        1.5,
        b"a",
        {"file": "a"},
        {"a"},
    ],
)
def test_a_value_that_is_not_a_sound_is_refused(value: Any) -> None:
    with pytest.raises(ValidationError):
        _Input(sound=value)


def test_a_station_is_valid_on_its_own() -> None:
    assert _Input(sound=Sound.station(0)).sound == Sound.station(0)


def test_a_list_is_held_as_a_tuple_and_copied() -> None:
    sounds: list[str | Sound] = ["a", Sound.file("b")]
    held = _Input(sound=sounds)

    sounds.append("c")

    assert held.sound == ("a", Sound.file("b"))


def test_a_list_that_is_changed_in_place_is_checked_when_it_is_sent() -> None:
    holder = _Input.model_construct(sound=["a"])
    assert holder.sound is not None
    holder.sound.append(5)  # type: ignore[union-attr]

    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(holder)


def test_a_station_put_into_a_list_in_place_is_caught() -> None:
    holder = _Input.model_construct(sound=["a"])
    holder.sound.append(Sound.station("x"))  # type: ignore[union-attr]

    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(holder)


def test_a_sound_that_was_built_wrongly_in_a_list_is_caught() -> None:
    bad = Sound.model_construct(kind="track", value="x")

    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(_Input.model_construct(sound=["a", bad]))


def test_assignment_and_copies_are_validated() -> None:
    holder = _Input(sound="a")

    holder.sound = [Sound.file("b")]
    assert _wire_dump(holder) == {"sound": [{"file": "b"}]}
    with pytest.raises(ValidationError):
        holder.sound = []
    assert holder.model_copy(update={"sound": ("x",)}).sound == ("x",)
    with pytest.raises(ValidationError):
        holder.model_copy(update={"sound": ["a"] * 5})


def test_a_held_value_is_accepted_again() -> None:
    holder = _Input(sound=["a", Sound.speech("b")])

    assert _Input.model_validate(holder.model_copy().__dict__) == holder
    assert holder.model_copy(deep=True) == holder


def test_none_is_not_sent_unless_the_field_is_left_unset() -> None:
    assert _wire_dump(_Input()) == {}


def test_the_input_of_a_list_is_not_shown_in_an_error() -> None:
    with pytest.raises(ValidationError) as error:
        _Input(sound=["secret-name", 12345])  # type: ignore[list-item]

    assert "12345" not in str(error.value)


def test_a_station_is_found_alone_or_in_a_list() -> None:
    assert _holds_station(Sound.station("x"))
    assert _holds_station([Sound.file("a"), Sound.station(1)])
    assert _holds_station((Sound.station(1),))
    assert not _holds_station("station")
    assert not _holds_station(Sound.file("a"))
    assert not _holds_station(["a", Sound.track(1)])
    assert not _holds_station(None)
