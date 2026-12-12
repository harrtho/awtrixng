"""Tests for the name types."""

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

import awtrixng
from awtrixng import AppName, MelodyName, Mp3Name, RequestModel
from awtrixng.models.base import _wire_dump
from awtrixng.models.names import check_app_name

_ADAPTERS: dict[str, TypeAdapter[str]] = {
    "app": TypeAdapter(AppName),
    "melody": TypeAdapter(MelodyName),
    "mp3": TypeAdapter(Mp3Name),
}
_MAXIMUM_LENGTHS = {"app": 32, "melody": 24, "mp3": 32}
_RESERVED = ["active", "next", "previous", "order"]


class _Request(RequestModel):
    app_name: AppName | None = None
    app_names: list[AppName] | None = None


@pytest.mark.parametrize("name", ["AppName", "MelodyName", "Mp3Name"])
def test_name_type_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize("kind", _ADAPTERS)
@pytest.mark.parametrize(
    "name", ["a", "Z", "0", "_", "-", "My_App-2", "Active", "actives"]
)
def test_valid_name_is_accepted(kind: str, name: str) -> None:
    assert _ADAPTERS[kind].validate_python(name) == name


@pytest.mark.parametrize(("kind", "length"), _MAXIMUM_LENGTHS.items())
def test_longest_name_is_accepted(kind: str, length: int) -> None:
    name = "a" * length

    assert _ADAPTERS[kind].validate_python(name) == name


@pytest.mark.parametrize(("kind", "length"), _MAXIMUM_LENGTHS.items())
def test_too_long_name_is_rejected(kind: str, length: int) -> None:
    with pytest.raises(ValidationError, match="a name must match"):
        _ADAPTERS[kind].validate_python("a" * (length + 1))


@pytest.mark.parametrize("kind", _ADAPTERS)
@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        "a b",
        " a",
        "a ",
        "a\n",
        "\na",
        "a\r\n",
        "a\0",
        ".",
        "..",
        "a.mp3",
        "a/b",
        "../a",
        "a\\b",
        "a%20b",
        "a?b",
        "a#b",
        "ä",
        # A digit, but not an ASCII one.
        "\u0661",
    ],
)
def test_invalid_name_is_rejected(kind: str, name: str) -> None:
    with pytest.raises(ValidationError):
        _ADAPTERS[kind].validate_python(name)


@pytest.mark.parametrize("kind", _ADAPTERS)
@pytest.mark.parametrize("value", [None, 1, b"a", bytearray(b"a"), ["a"]])
def test_name_of_wrong_type_is_rejected(kind: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        _ADAPTERS[kind].validate_python(value)


@pytest.mark.parametrize("name", _RESERVED)
def test_reserved_app_name_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError, match="is reserved"):
        _ADAPTERS["app"].validate_python(name)


@pytest.mark.parametrize("kind", ["melody", "mp3"])
@pytest.mark.parametrize("name", _RESERVED)
def test_reserved_app_name_can_name_a_sound(kind: str, name: str) -> None:
    assert _ADAPTERS[kind].validate_python(name) == name


def test_name_error_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="a name must match"):
        _ADAPTERS["app"].validate_python("a b")


def test_name_can_be_used_in_a_model() -> None:
    assert _Request(app_name="a").app_name == "a"
    with pytest.raises(ValidationError):
        _Request(app_name="order")


@pytest.mark.parametrize("value", [None, "a b", "order", str])
def test_invalid_name_added_in_place_is_not_sent(value: Any) -> None:
    request = _Request(app_names=["a"])
    assert request.app_names is not None
    request.app_names.append(value)

    with pytest.raises(ValueError, match="_Request holds an invalid value"):
        _wire_dump(request)


@pytest.mark.parametrize("name", ["a", "Z", "My_App-2", "Active", "a" * 32])
def test_check_app_name_returns_a_valid_name(name: str) -> None:
    assert check_app_name(name) == name


@pytest.mark.parametrize("name", _RESERVED)
def test_check_app_name_refuses_a_reserved_name(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        check_app_name(name)


@pytest.mark.parametrize(
    "name", ["", ".", "..", "a b", "a/b", "a.b", "ä", "a" * 33, "a\n", "a\ud800"]
)
def test_check_app_name_refuses_a_name_that_does_not_match(name: str) -> None:
    with pytest.raises(ValueError, match="a name must match"):
        check_app_name(name)


@pytest.mark.parametrize("name", [None, 1, b"a", ["a"], 1.5])
def test_check_app_name_refuses_a_name_that_is_no_text(name: Any) -> None:
    with pytest.raises(ValueError, match="a name must be a str"):
        check_app_name(name)


def test_the_message_of_a_refused_name_does_not_hold_it() -> None:
    with pytest.raises(ValueError, match=r".") as error:
        check_app_name("SECRET-VALUE-7731/x")

    assert "SECRET-VALUE-7731" not in str(error.value)
