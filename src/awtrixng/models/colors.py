"""Colors in requests and answers."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Final, Self, TypeAlias

from pydantic import (
    GetCoreSchemaHandler,
    GetJsonSchemaHandler,
    PlainSerializer,
    PlainValidator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema, core_schema

# The largest packed ``0xRRGGBB`` number.
MAX_PACKED_COLOR: Final = 0xFFFFFF
_HEX_COLOR = re.compile(r"#?([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})")
# The ends of a signed 32-bit number. For the first hue beyond either end,
# awtrix-linux showed the color of another angle.
_LOWEST_HUE: Final = -(2**31)
_HIGHEST_HUE: Final = 2**31 - 1


def _is_whole_number(value: object) -> bool:
    # bool is a subclass of int, but True is not meant as a number here.
    return isinstance(value, int) and not isinstance(value, bool)


def _check_range(name: str, value: int, maximum: int, *, minimum: int = 0) -> None:
    if not _is_whole_number(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an int from {minimum} to {maximum}")


@dataclass(frozen=True)
class Color:
    """An RGB color with channels from 0 to 255.

    As the type of a model field it also reads a hex string and a packed
    ``0xRRGGBB`` number, and is dumped as ``"#RRGGBB"``.
    """

    r: int
    g: int
    b: int

    def __post_init__(self) -> None:
        _check_range("r", self.r, 255)
        _check_range("g", self.g, 255)
        _check_range("b", self.b, 255)

    @classmethod
    def from_int(cls, value: int) -> Self:
        """Return the color of a packed ``0xRRGGBB`` number."""
        _check_range("a packed color", value, MAX_PACKED_COLOR)
        return cls(value >> 16, value >> 8 & 0xFF, value & 0xFF)

    @classmethod
    def from_hex(cls, text: str) -> Self:
        """Return the color of ``"#RRGGBB"`` or ``"#RGB"``, ``#`` is optional."""
        match = _HEX_COLOR.fullmatch(text)
        if match is None:
            raise ValueError("a hex color must have the form #RRGGBB or #RGB")
        digits = match[1]
        if len(digits) == 3:
            digits = "".join(digit * 2 for digit in digits)
        return cls.from_int(int(digits, 16))

    def to_hex(self) -> str:
        """Return the color as ``"#RRGGBB"``."""
        return f"#{self.r:02X}{self.g:02X}{self.b:02X}"

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source: type[Any], handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        return core_schema.no_info_plain_validator_function(
            _parse_color,
            serialization=core_schema.plain_serializer_function_ser_schema(
                _color_to_hex
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        if handler.mode == "serialization":
            return {"type": "string", "pattern": "^#[0-9A-F]{6}$"}
        return {
            "anyOf": [
                {"type": "string", "pattern": f"^{_HEX_COLOR.pattern}$"},
                {"type": "integer", "minimum": 0, "maximum": MAX_PACKED_COLOR},
            ]
        }


@dataclass(frozen=True)
class Hsv:
    """A color as hue, saturation and value, converted by the clock.

    The hue is an angle in degrees, a whole number from -2147483648 to
    2147483647, so it can be negative or above 360. It is sent as it is.
    Saturation and value are percentages from 0 to 100.
    """

    h: int
    s: int
    v: int

    def __post_init__(self) -> None:
        _check_range("h", self.h, minimum=_LOWEST_HUE, maximum=_HIGHEST_HUE)
        _check_range("s", self.s, 100)
        _check_range("v", self.v, 100)


def _parse_color(value: object) -> Color:
    if isinstance(value, Color):
        return value
    if isinstance(value, str):
        return Color.from_hex(value)
    if isinstance(value, int):
        return Color.from_int(value)
    raise ValueError("not a color")


def _color_to_hex(value: object) -> str:
    # A list that was changed in place can hold other forms than a Color.
    return _parse_color(value).to_hex()


def _parse_color_value(value: object) -> Color | Hsv:
    if isinstance(value, Hsv):
        return value
    if isinstance(value, list) and len(value) == 4 and value[0] == "HSV":
        return Hsv(*value[1:])
    if isinstance(value, list | tuple) and len(value) == 3:
        return Color(*value)
    return _parse_color(value)


def _color_to_wire(value: object) -> str | list[str | int]:
    # A list that was changed in place can hold any form of a color.
    color = _parse_color_value(value)
    if isinstance(color, Hsv):
        return ["HSV", color.h, color.s, color.v]
    return color.to_hex()


# A request field for a color. It accepts a Color, an Hsv, a hex string, a
# packed 0xRRGGBB number, [r, g, b] as a list or tuple and the list
# ["HSV", h, s, v], and holds a Color or an Hsv. The sequence type is wider than
# that: with two list types, mypy rejects a literal such as ["HSV", 0, 0, 0].
ColorValue: TypeAlias = Annotated[
    Color | Hsv | str | int | Sequence[int | str],
    PlainValidator(_parse_color_value),
    PlainSerializer(_color_to_wire),
]
