"""Tests for the controls of a virtual gamepad and their datagram."""

import struct
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import SecretStr

import awtrixng
from awtrixng import GamepadButton, GamepadControls, encode_controls, virtual_gamepad
from tests.gamepad_datagram import Receiver, decode

_TOKEN = "00112233445566778899aabbccddeeff"
_MARK = "MARKER-6642-ne"
_BITS = {
    "A": 0,
    "B": 1,
    "X": 3,
    "Y": 4,
    "L1": 6,
    "R1": 7,
    "L2": 8,
    "R2": 9,
    "SELECT": 10,
    "START": 11,
    "HOME": 12,
    "L3": 13,
    "R3": 14,
}


def test_the_names_are_exported() -> None:
    for name in ("GamepadButton", "GamepadControls", "encode_controls"):
        assert name in awtrixng.__all__
    assert awtrixng.GamepadButton is GamepadButton


def test_the_module_is_public() -> None:
    assert virtual_gamepad.GamepadControls is GamepadControls


def test_the_buttons_are_named_by_the_bit_of_the_upstream_description() -> None:
    assert {button.name: int(button) for button in GamepadButton} == _BITS


def test_the_bits_two_and_five_name_no_button() -> None:
    assert {int(button) for button in GamepadButton}.isdisjoint({2, 5})


# The datagram that is worked out by hand: the version 1, the 16 bytes of the
# token, the sequence 1 as 01 00 00 00, the buttons A (bit 0) and START (bit 11)
# as 0x801, that is 01 08 00 00, the D-pad 2, the sticks 00 ff 00 ff, and the
# triggers 0a ff.
_GOLDEN = bytes.fromhex(
    "0100112233445566778899aabbccddeeff01000000010800000200ff00ff0aff"
)


def test_the_datagram_of_a_known_state_is_the_one_worked_out_by_hand() -> None:
    controls = GamepadControls(
        buttons=[GamepadButton.A, GamepadButton.START],
        dpad=2,
        lx=0,
        ly=255,
        rx=0,
        ry=255,
        lt=10,
        rt=255,
    )

    assert encode_controls(_TOKEN, 1, controls) == _GOLDEN
    assert len(_GOLDEN) == 32


def test_the_released_controls_are_a_datagram_with_the_centre_and_no_button() -> None:
    datagram = encode_controls(_TOKEN, 5, GamepadControls.released())

    assert datagram == bytes.fromhex(
        "0100112233445566778899aabbccddeeff0500000000000000ff808080800000"
    )
    assert GamepadControls.released() == GamepadControls()


@pytest.mark.parametrize("name", list(_BITS))
def test_every_button_sets_its_own_bit_and_no_other(name: str) -> None:
    button = GamepadButton[name]
    controls = GamepadControls(buttons=[button])

    datagram = encode_controls(_TOKEN, 1, controls)

    assert struct.unpack_from("<I", datagram, 21)[0] == 1 << _BITS[name]
    assert controls.mask == 1 << _BITS[name]
    assert controls.pressed == {button}


def test_all_buttons_together_are_the_union_of_the_bits() -> None:
    controls = GamepadControls(buttons=list(GamepadButton))

    assert controls.mask == sum(1 << bit for bit in _BITS.values())
    assert controls.mask == 0x7FDB


@pytest.mark.parametrize(
    "buttons",
    [
        [GamepadButton.A, GamepadButton.START],
        ["A", "START"],
        ["a", "start"],
        ["A", GamepadButton.START],
        (GamepadButton.START, GamepadButton.A),
        {"A", "Start"},
        frozenset({GamepadButton.A, GamepadButton.START}),
        iter(["a", "start"]),
        0x801,
        (GamepadButton.A for _ in range(2)),
    ],
    ids=[
        "buttons",
        "names",
        "lower",
        "mixed",
        "tuple",
        "set",
        "frozenset",
        "iterator",
        "mask",
        "generator",
    ],
)
def test_the_buttons_can_be_given_as_buttons_names_or_a_mask(buttons: Any) -> None:
    controls = GamepadControls(buttons=buttons)

    if isinstance(buttons, int):
        assert controls.mask == 0x801
        assert controls.pressed == {GamepadButton.A, GamepadButton.START}
    elif controls.pressed == {GamepadButton.A}:
        assert controls.mask == 1
    else:
        assert controls.mask == 0x801


def test_a_single_button_is_a_set_of_one_and_is_no_mask() -> None:
    controls = GamepadControls(buttons=GamepadButton.START)

    assert controls.pressed == {GamepadButton.START}
    assert controls.mask == 1 << 11


def test_the_buttons_are_kept_as_a_frozen_set_and_equal_controls_are_equal() -> None:
    first = GamepadControls(buttons=["A", "start"])
    second = GamepadControls(buttons=0x801)

    assert first == second
    assert hash(first) == hash(second)
    assert isinstance(first.buttons, frozenset)
    with pytest.raises(AttributeError):
        first.dpad = 3  # type: ignore[misc]


@pytest.mark.parametrize(
    "buttons",
    [
        1 << 2,
        1 << 5,
        1 << 15,
        1 << 31,
        -1,
        0x7FDB | 1 << 2,
        2**32,
    ],
)
def test_a_mask_with_a_bit_that_is_no_button_is_refused(buttons: int) -> None:
    with pytest.raises(ValueError, match="bit that is no button"):
        GamepadControls(buttons=buttons)


@pytest.mark.parametrize(
    "buttons", ["NOPE", "", "AB", "a b", _MARK, "\u017ftart", "\u212a", "\uff21"]
)
def test_a_name_that_is_no_button_is_refused_without_the_name(buttons: str) -> None:
    with pytest.raises(ValueError, match="name that is no button") as caught:
        GamepadControls(buttons=[buttons])

    assert _MARK not in str(caught.value)
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "buttons",
    [True, False, 1.0, None, "A", b"A", [0], [1.0], [None], [True], [[]], object()],
)
def test_buttons_of_another_type_are_refused(buttons: Any) -> None:
    with pytest.raises(ValueError, match="buttons must"):
        GamepadControls(buttons=buttons)


def test_a_text_is_not_an_iterable_of_buttons() -> None:
    with pytest.raises(ValueError, match="not a text"):
        GamepadControls(buttons="START")


@pytest.mark.parametrize("name", ["lx", "ly", "rx", "ry", "lt", "rt"])
@pytest.mark.parametrize("value", [0, 1, 127, 128, 255])
def test_an_axis_or_a_trigger_takes_every_value_from_0_to_255(
    name: str, value: int
) -> None:
    controls = GamepadControls(**{name: value})

    assert getattr(controls, name) == value


@pytest.mark.parametrize("name", ["lx", "ly", "rx", "ry", "lt", "rt"])
@pytest.mark.parametrize("value", [-1, 256, 2**31, -(2**31)])
def test_an_axis_or_a_trigger_out_of_its_range_is_refused(
    name: str, value: int
) -> None:
    with pytest.raises(ValueError, match=f"{name} must be between 0 and 255"):
        GamepadControls(**{name: value})


@pytest.mark.parametrize("value", [-1, 0, 1, 7])
def test_the_dpad_takes_minus_one_and_0_to_7(value: int) -> None:
    assert GamepadControls(dpad=value).dpad == value


@pytest.mark.parametrize("value", [-2, 8, 255, -128])
def test_a_dpad_out_of_its_range_is_refused(value: int) -> None:
    with pytest.raises(ValueError, match="dpad must be between -1 and 7"):
        GamepadControls(dpad=value)


@pytest.mark.parametrize("name", ["dpad", "lx", "ly", "rx", "ry", "lt", "rt"])
@pytest.mark.parametrize("value", [True, False, 1.0, 0.0, "1", None, b"1", [1]])
def test_no_value_of_another_type_is_taken_also_no_bool(name: str, value: Any) -> None:
    with pytest.raises(ValueError, match=f"{name} must be an int, not "):
        GamepadControls(**{name: value})


@pytest.mark.parametrize("sequence", [0, 1, 2**32 - 1])
def test_the_sequence_takes_the_whole_range_of_32_bits(sequence: int) -> None:
    datagram = encode_controls(_TOKEN, sequence, GamepadControls())

    assert struct.unpack_from("<I", datagram, 17)[0] == sequence


@pytest.mark.parametrize("sequence", [-1, 2**32, 2**64])
def test_a_sequence_out_of_its_range_is_refused_without_the_value(
    sequence: int,
) -> None:
    with pytest.raises(ValueError, match="sequence must be between") as caught:
        encode_controls(_TOKEN, sequence, GamepadControls())

    assert str(sequence) not in str(caught.value)


@pytest.mark.parametrize("sequence", [True, 1.0, "1", None, b"1"])
def test_a_sequence_of_another_type_is_refused(sequence: Any) -> None:
    with pytest.raises(ValueError, match="sequence must be an int"):
        encode_controls(_TOKEN, sequence, GamepadControls())


@pytest.mark.parametrize(
    "token",
    [
        _TOKEN,
        _TOKEN.upper(),
        SecretStr(_TOKEN),
        SecretStr(_TOKEN.upper()),
        bytes.fromhex(_TOKEN),
        bytearray.fromhex(_TOKEN),
        memoryview(bytes.fromhex(_TOKEN)),
    ],
    ids=["hex", "upper", "secret", "secret-upper", "bytes", "bytearray", "view"],
)
def test_the_token_can_be_hex_a_secret_or_16_bytes(token: Any) -> None:
    assert encode_controls(token, 1, GamepadControls.released())[1:17] == bytes.fromhex(
        _TOKEN
    )


@pytest.mark.parametrize(
    "token",
    [
        "",
        _TOKEN[:-1],
        _TOKEN + "0",
        "g" * 32,
        " " + _TOKEN[1:],
        _TOKEN + "\n",
        "\u0660" * 32,
        SecretStr(_TOKEN[:-2]),
        bytes(15),
        bytes(17),
        b"",
    ],
)
def test_a_token_of_the_wrong_length_or_alphabet_is_refused(token: Any) -> None:
    with pytest.raises(ValueError, match="token must be 32 hexadecimal digits"):
        encode_controls(token, 1, GamepadControls())


@pytest.mark.parametrize("token", [None, 5, True, 1.0, [1] * 16, object()])
def test_a_token_of_another_type_is_refused(token: Any) -> None:
    with pytest.raises(ValueError, match="token must be a str"):
        encode_controls(token, 1, GamepadControls())


@pytest.mark.parametrize(
    "token",
    [
        _TOKEN[:-1],
        _TOKEN + "0",
        SecretStr(_TOKEN + "0"),
        bytes.fromhex(_TOKEN) + b"x",
        _TOKEN[:-1] + "g",
    ],
)
def test_no_error_shows_the_token(token: Any) -> None:
    with pytest.raises(ValueError) as caught:
        encode_controls(token, 1, GamepadControls())

    shown = f"{caught.value!s} {caught.value!r} {caught.value.args}"
    assert _TOKEN[:12] not in shown
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_no_error_for_a_sequence_or_controls_shows_the_token() -> None:
    calls: list[Callable[[], object]] = [
        lambda: encode_controls(_TOKEN, -1, GamepadControls()),
        lambda: encode_controls(_TOKEN, 1, None),  # type: ignore[arg-type]
        lambda: encode_controls(_TOKEN, "1", GamepadControls()),  # type: ignore[arg-type]
    ]
    for call in calls:
        with pytest.raises(ValueError) as caught:
            call()

        assert _TOKEN not in str(caught.value)
        assert _TOKEN not in repr(caught.value)


@pytest.mark.parametrize("controls", [None, 5, "controls", {"dpad": 1}, object()])
def test_controls_of_another_type_are_refused(controls: Any) -> None:
    with pytest.raises(ValueError, match="controls must be GamepadControls"):
        encode_controls(_TOKEN, 1, controls)


def test_the_controls_do_not_show_a_token() -> None:
    assert "token" not in repr(GamepadControls())


# The test decoder, which is written from the upstream description and shares
# nothing with the encoder.


def test_the_decoder_reads_the_datagram_that_was_worked_out_by_hand() -> None:
    decoded = decode(_GOLDEN)

    assert decoded is not None
    token, controls = decoded
    assert token == bytes.fromhex(_TOKEN)
    assert (controls.sequence, controls.buttons, controls.dpad) == (1, 0x801, 2)
    assert (controls.lx, controls.ly, controls.rx, controls.ry) == (0, 255, 0, 255)
    assert (controls.lt, controls.rt) == (10, 255)


@pytest.mark.parametrize(
    "buttons", [0, 1, 0x801, 0x7FDB], ids=["none", "a", "a-start", "all"]
)
@pytest.mark.parametrize("dpad", [-1, 0, 3, 7])
def test_what_is_encoded_is_what_the_decoder_reads(buttons: int, dpad: int) -> None:
    controls = GamepadControls(
        buttons=buttons, dpad=dpad, lx=1, ly=2, rx=3, ry=4, lt=5, rt=6
    )

    decoded = decode(encode_controls(_TOKEN, 99, controls))

    assert decoded is not None
    assert decoded[1].buttons == buttons
    assert decoded[1].dpad == dpad
    assert decoded[1].sequence == 99
    assert (decoded[1].lx, decoded[1].ly, decoded[1].rx, decoded[1].ry) == (1, 2, 3, 4)
    assert (decoded[1].lt, decoded[1].rt) == (5, 6)


def test_the_decoder_reads_a_dpad_outside_of_0_to_7_as_released() -> None:
    for value in (8, 100, -2, -128):
        datagram = bytearray(_GOLDEN)
        datagram[25] = value & 0xFF

        decoded = decode(bytes(datagram))

        assert decoded is not None
        assert decoded[1].dpad == -1


@pytest.mark.parametrize(
    "data",
    [
        b"",
        _GOLDEN[:31],
        _GOLDEN + b"\0",
        b"\x02" + _GOLDEN[1:],
        b"\x00" + _GOLDEN[1:],
    ],
    ids=["empty", "31-bytes", "33-bytes", "version-2", "version-0"],
)
def test_the_decoder_ignores_a_datagram_that_is_no_datagram(data: bytes) -> None:
    assert decode(data) is None
    assert Receiver(_TOKEN).receive(data) is False


def test_the_receiver_takes_a_higher_sequence_and_ignores_a_lower_or_equal_one() -> (
    None
):
    receiver = Receiver(_TOKEN)

    results = [
        receiver.receive(encode_controls(_TOKEN, sequence, GamepadControls()))
        for sequence in (7, 8, 8, 5, 9, 2**32 - 1, 2**32 - 1)
    ]

    assert results == [True, True, False, False, True, True, False]


def test_the_receiver_takes_any_sequence_as_the_first_and_ignores_a_foreign_token() -> (
    None
):
    receiver = Receiver(_TOKEN)

    assert receiver.receive(encode_controls(_TOKEN, 0, GamepadControls())) is True
    assert receiver.receive(encode_controls("ff" * 16, 50, GamepadControls())) is False
    assert receiver.receive(encode_controls(_TOKEN, 0, GamepadControls())) is False
    assert receiver.receive(encode_controls(_TOKEN, 1, GamepadControls())) is True
