"""Tests for the icon types of the payload."""

import base64
import errno
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import IconMode, PlacedIcon, Screen, icon_data_url
from awtrixng.models import icons
from awtrixng.models.base import _wire_dump
from tests.images import gif_bytes, jpeg_stub
from tests.windows_folders import open_folders_as_on_windows

_GIF_PREFIX = "data:image/gif;base64,"
_JPEG_PREFIX = "data:image/jpeg;base64,"


def _png() -> bytes:
    return Screen.model_validate(
        {"width": 1, "height": 1, "pixels": [0xFF0000]}
    ).to_png()


def _decode(url: str) -> bytes:
    return base64.b64decode(url.partition(",")[2], validate=True)


class _Path:
    """A path object that is no Path."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def __fspath__(self) -> str:
        return str(self._path)


class _BytesPath:
    def __fspath__(self) -> bytes:
        return b"/tmp/icon.gif"


def test_the_icon_types_are_exported() -> None:
    assert {"IconMode", "PlacedIcon", "icon_data_url"} <= set(awtrixng.__all__)


def test_the_icon_modes() -> None:
    assert get_args(IconMode) == ("fixed", "pushOnce", "push")


def test_wire_names() -> None:
    assert list(PlacedIcon.model_fields) == ["icon", "x", "y"]
    assert {name: field.alias for name, field in PlacedIcon.model_fields.items()} == {
        "icon": "icon",
        "x": "x",
        "y": "y",
    }


def test_only_the_given_values_are_sent() -> None:
    assert _wire_dump(PlacedIcon(icon="lamp")) == {"icon": "lamp"}
    assert _wire_dump(PlacedIcon(icon="lamp", y=2)) == {"icon": "lamp", "y": 2}


def test_zero_positions_are_sent() -> None:
    assert _wire_dump(PlacedIcon(icon="lamp", x=0, y=0)) == {
        "icon": "lamp",
        "x": 0,
        "y": 0,
    }


def test_an_empty_icon_is_sent_unchanged() -> None:
    # The clock answers an empty icon with an error, so it is left to the clock.
    assert _wire_dump(PlacedIcon(icon="")) == {"icon": ""}


@pytest.mark.parametrize("position", [-65535, -1, 65535, 65536, 2**32 + 3])
def test_positions_are_sent_unchanged(position: int) -> None:
    # The clock refuses a position outside -65535 to 65535, so there is no check.
    assert _wire_dump(PlacedIcon(icon="lamp", x=position)) == {
        "icon": "lamp",
        "x": position,
    }


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"x": 1},
        {"icon": None},
        {"icon": 5},
        {"icon": "lamp", "x": None},
        {"icon": "lamp", "y": None},
        {"icon": "lamp", "x": 1.5},
        {"icon": "lamp", "x": True},
        {"icon": "lamp", "y": "1"},
        {"icon": "lamp", "z": 1},
    ],
)
def test_invalid_icons_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PlacedIcon(**values)


def test_the_icon_is_not_a_positional_argument() -> None:
    icon_type: Any = PlacedIcon
    with pytest.raises(TypeError):
        icon_type("lamp")


def test_a_position_that_is_assigned_is_checked() -> None:
    icon = PlacedIcon(icon="lamp", x=1)

    with pytest.raises(ValidationError):
        icon.x = 1.5  # type: ignore[assignment]

    assert _wire_dump(icon) == {"icon": "lamp", "x": 1}


def test_the_generated_gif_is_well_formed() -> None:
    data = gif_bytes(3, 2, (1, 2, 3))

    assert data[:6] == b"GIF89a"
    assert data[6:10] == b"\x03\x00\x02\x00"
    assert data[13:19] == bytes((0, 0, 0, 1, 2, 3))
    assert data.endswith(b"\x00;")


@pytest.mark.parametrize("size", [0, 1, 2, 3, 4, 5, 100])
def test_bytes_are_encoded_without_loss(size: int) -> None:
    data = gif_bytes(1, 1) + bytes(range(size))

    url = icon_data_url(data)

    assert url.startswith(_GIF_PREFIX)
    assert _decode(url) == data


def test_a_gif_gets_the_gif_type() -> None:
    assert icon_data_url(gif_bytes(8, 8)).startswith(_GIF_PREFIX)


def test_an_old_gif_gets_the_gif_type() -> None:
    assert icon_data_url(b"GIF87a" + b"\x00" * 4).startswith(_GIF_PREFIX)


def test_a_jpeg_gets_the_jpeg_type() -> None:
    url = icon_data_url(jpeg_stub())

    assert url.startswith(_JPEG_PREFIX)
    assert _decode(url) == jpeg_stub()


def test_the_result_is_one_line_of_ascii() -> None:
    url = icon_data_url(gif_bytes(40, 40))

    assert url.isascii()
    assert len(url.split()) == 1
    assert len(url) > 76


def test_the_result_is_a_valid_icon() -> None:
    assert awtrixng.Payload(icon=icon_data_url(gif_bytes(8, 8))).icon is not None


def test_a_path_is_read(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(gif_bytes(8, 8))

    assert icon_data_url(file) == icon_data_url(gif_bytes(8, 8))


def test_any_path_object_is_read(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(gif_bytes(8, 8))

    assert icon_data_url(_Path(file)) == icon_data_url(gif_bytes(8, 8))


def test_the_kind_comes_from_the_content_and_not_from_the_name(tmp_path: Path) -> None:
    file = tmp_path / "lamp.png"
    file.write_bytes(jpeg_stub())

    assert icon_data_url(file).startswith(_JPEG_PREFIX)


def test_a_file_is_read_again_each_time(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(gif_bytes(8, 8))
    first = icon_data_url(file)
    file.write_bytes(gif_bytes(8, 8, (0, 255, 0)))

    assert icon_data_url(file) != first


@pytest.mark.parametrize(
    "source",
    ["lamp.gif", bytearray(gif_bytes(8, 8)), memoryview(gif_bytes(8, 8)), None, 5],
)
def test_a_source_of_another_type_is_refused(source: object) -> None:
    with pytest.raises(TypeError):
        icon_data_url(source)  # type: ignore[arg-type]


def test_a_str_is_refused_with_a_hint() -> None:
    with pytest.raises(TypeError, match=r"pathlib\.Path"):
        icon_data_url("lamp.gif")  # type: ignore[arg-type]


def test_a_path_object_of_bytes_is_refused() -> None:
    with pytest.raises(TypeError):
        icon_data_url(_BytesPath())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"GIF88a",
        b"GIF8",
        b"\xff\xd8",
        b"\xff\xd8\x00",
        b"BM" + b"\x00" * 20,
        b"RIFF\x00\x00\x00\x00WEBP",
        b"text",
        b" GIF89a",
    ],
)
def test_other_content_is_refused(data: bytes) -> None:
    with pytest.raises(ValueError, match="GIF or a JPEG"):
        icon_data_url(data)


def test_a_png_is_refused_with_a_hint() -> None:
    with pytest.raises(ValueError, match="PNG is not supported"):
        icon_data_url(_png())


def test_a_png_is_refused_whatever_its_name(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(_png())

    with pytest.raises(ValueError, match="PNG"):
        icon_data_url(file)


def test_an_empty_file_is_refused(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(b"")

    with pytest.raises(ValueError, match="GIF or a JPEG"):
        icon_data_url(file)


def test_a_missing_file_raises_the_error_of_the_system(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        icon_data_url(tmp_path / "none.gif")


def test_a_folder_raises_the_error_of_the_system(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        icon_data_url(tmp_path)


def test_a_folder_raises_is_a_directory_error(tmp_path: Path) -> None:
    folder = tmp_path / "lamp.gif"
    folder.mkdir()

    with pytest.raises(IsADirectoryError) as caught:
        icon_data_url(folder)

    assert repr(str(folder)) in str(caught.value)


def test_a_folder_refused_as_on_windows_raises_is_a_directory_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "lamp.gif"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)

    with pytest.raises(IsADirectoryError) as caught:
        icon_data_url(folder)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)


def test_the_size_limit_applies_to_files_and_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(icons, "_MAX_IMAGE_BYTES", 64)
    exact = gif_bytes(1, 1).ljust(64, b"\x00")
    over = exact + b"\x00"
    file = tmp_path / "lamp.gif"

    assert _decode(icon_data_url(exact)) == exact
    with pytest.raises(ValueError, match="cannot be sent"):
        icon_data_url(over)
    file.write_bytes(exact)
    assert _decode(icon_data_url(file)) == exact
    file.write_bytes(over)
    with pytest.raises(ValueError, match="cannot be sent"):
        icon_data_url(file)


@pytest.mark.skipif(not Path("/dev/zero").exists(), reason="needs /dev/zero")
def test_a_file_without_an_end_is_not_read_to_the_end() -> None:
    with pytest.raises(ValueError, match="cannot be sent"):
        icon_data_url(Path("/dev/zero"))


def test_the_limit_is_two_mebibytes() -> None:
    assert icons._MAX_IMAGE_BYTES == 2 * 1024 * 1024


def test_the_error_does_not_show_the_image() -> None:
    with pytest.raises(ValueError, match="GIF or a JPEG") as error:
        icon_data_url(b"secret-bytes")

    assert "secret" not in str(error.value)
