"""Code as a user of the library writes it. mypy must accept all of it.

It follows the example of section 3.3 of the feature specification as far as
its classes exist. The tests also run this code.
"""

from collections.abc import AsyncGenerator, Generator, Sequence
from contextlib import aclosing, closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, assert_type

import httpx
from pydantic import JsonValue, SecretStr, TypeAdapter

from awtrixng import (
    UNSET,
    Activation,
    AppInfo,
    AppName,
    AsyncAwtrixClient,
    AsyncGamepadSender,
    AsyncGamepadSession,
    AsyncPushedAppKeeper,
    AudioGroupState,
    AudioState,
    AwtrixClient,
    Backup,
    BackupDescription,
    BackupFailure,
    BackupFormatError,
    BackupKind,
    BackupRestoreError,
    BackupRestoreResult,
    BackupSkipped,
    BackupWarning,
    BadRequestError,
    BuiltinAppConfig,
    BuiltinAppField,
    Color,
    ColorValue,
    ConfigWriteResult,
    DeviceState,
    DiscoveredClock,
    DiscoveryError,
    DisplayState,
    DrawCircle,
    DrawCommand,
    Drawing,
    DrawLine,
    DrawPixel,
    DrawPixels,
    DrawRect,
    DrawText,
    DrawValue,
    FileList,
    FirmwareExport,
    FirmwareUpdateError,
    FirmwareUpdateResult,
    GamepadButton,
    GamepadControls,
    GamepadDevice,
    GamepadRemote,
    GamepadRemoteSession,
    GamepadSender,
    GamepadSendError,
    GamepadSession,
    GamepadState,
    Hsv,
    IconMode,
    IconOrigin,
    Layout,
    LayoutBox,
    LayoutChart,
    LayoutRegion,
    LogPage,
    Melody,
    MelodyList,
    MelodyName,
    Mp3File,
    Mp3List,
    Mp3Name,
    MqttTlsState,
    Notification,
    OAuthList,
    OAuthStatus,
    PaletteStop,
    PaletteValue,
    Payload,
    PlacedIcon,
    PushedApp,
    PushedAppKeeper,
    RadioState,
    RadioStation,
    RepushError,
    RepushResult,
    RequestModel,
    ResponseModel,
    RestoreApplied,
    RestoreRejectedError,
    RestoreResult,
    Screen,
    ScriptConfig,
    ScriptConfigField,
    ScriptErrorInfo,
    ScriptResult,
    ScriptSound,
    ScriptSoundList,
    Scroll,
    ScrollDirection,
    ScrollEntry,
    ScrollMode,
    ScrollSettings,
    ScrollWhenFits,
    SecretKeyStatus,
    SecretStatus,
    SecretValue,
    Settings,
    SettingsUpdate,
    SharedValue,
    Sound,
    SoundInput,
    SpeechVoice,
    StoredFile,
    SystemConfig,
    SystemUpdate,
    TextAlign,
    TextCase,
    TextFragment,
    Unset,
    VoiceConfig,
    VoiceState,
    VoiceUpdate,
    WeekdayBar,
    WeekdayBarUpdate,
    encode_controls,
    icon_data_url,
)
from awtrixng.discovery import (
    discover,
    discover_async,
    discover_mdns,
    discover_mdns_async,
)


class Login(RequestModel):
    """Stand-in for a request with a secret."""

    username: str | None = None
    password: SecretValue | None = None


class State(ResponseModel):
    """Stand-in for an answer with a color."""

    text_color: Color
    palette_colors: list[Color] | None = None


class Selection(RequestModel):
    """Stand-in for a request with names."""

    app: AppName | None = None
    melody: MelodyName | None = None
    mp3: Mp3Name | None = None


def open_clock() -> None:
    with AwtrixClient("awtrix.local", username="admin", password="secret") as clock:
        assert_type(clock, AwtrixClient)


def open_clock_with_all_options(transport: httpx.BaseTransport) -> None:
    clock = AwtrixClient(
        "http://awtrix.local",
        port=8080,
        username="admin",
        password=SecretStr("secret"),
        timeout=5,
        upload_timeout=60.0,
        max_retries=0,
        allow_web_ui_routes=True,
        transport=transport,
    )
    clock.close()


async def open_async_clock() -> None:
    async with AsyncAwtrixClient(
        "awtrix.local", username="admin", password="secret"
    ) as clock:
        assert_type(clock, AsyncAwtrixClient)


async def open_async_clock_with_all_options(
    transport: httpx.AsyncBaseTransport,
) -> None:
    clock = AsyncAwtrixClient(
        "http://awtrix.local",
        port=8080,
        username="admin",
        password=SecretStr("secret"),
        timeout=5,
        upload_timeout=60.0,
        max_retries=0,
        allow_web_ui_routes=True,
        transport=transport,
    )
    await clock.aclose()


def current_app(clock: AwtrixClient) -> str | None:
    state = clock.device.state()
    assert_type(state, DeviceState)
    assert_type(clock.device.version(), str)
    return state.current_app


async def current_app_of_async_clock(clock: AsyncAwtrixClient) -> str | None:
    state = await clock.device.state()
    assert_type(state, DeviceState)
    assert_type(await clock.device.version(), str)
    return state.current_app


def set_indicators(clock: AwtrixClient) -> None:
    clock.indicators.set(1, color="#FF0000", blink_ms=500)
    clock.indicators.set(2, color=Hsv(120, 100, 100), fade_ms=timedelta(seconds=1))
    clock.indicators.set(3, color=(0, 0, 255), blink_ms=timedelta(0), fade_ms=900)
    clock.indicators.set(3, color=None)


async def set_indicators_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.indicators.set(1, color="#FF0000", blink_ms=500)
    await clock.indicators.set(
        2, color=Hsv(120, 100, 100), fade_ms=timedelta(seconds=1)
    )
    await clock.indicators.set(3, color=(0, 0, 255), blink_ms=timedelta(0), fade_ms=900)
    await clock.indicators.set(3, color=None)


def clear_indicators(clock: AwtrixClient) -> None:
    for indicator in range(1, 4):
        clock.indicators.clear(indicator)


async def clear_indicators_of_async_clock(clock: AsyncAwtrixClient) -> None:
    for indicator in range(1, 4):
        await clock.indicators.clear(indicator)


def blink(clock: AwtrixClient, color: ColorValue | Unset | None = UNSET) -> None:
    clock.indicators.set(1, color=color, blink_ms=500)


async def blink_on_async_clock(
    clock: AsyncAwtrixClient, color: ColorValue | Unset | None = UNSET
) -> None:
    await clock.indicators.set(1, color=color, blink_ms=500)


def copy_indicator_color(clock: AwtrixClient) -> None:
    indicators = clock.device.state().indicators
    if indicators and indicators[0].color is not None:
        clock.indicators.set(2, color=indicators[0].color)


async def copy_indicator_color_of_async_clock(clock: AsyncAwtrixClient) -> None:
    indicators = (await clock.device.state()).indicators
    if indicators and indicators[0].color is not None:
        await clock.indicators.set(2, color=indicators[0].color)


def switch_display(clock: AwtrixClient) -> None:
    state = clock.display.state()
    assert_type(state, DisplayState)
    if state.power:
        clock.display.off()
    clock.display.on()


async def switch_display_of_async_clock(clock: AsyncAwtrixClient) -> None:
    state = await clock.display.state()
    assert_type(state, DisplayState)
    if state.power:
        await clock.display.off()
    await clock.display.on()


def read_the_audio_state(clock: AwtrixClient) -> str | None:
    state = clock.audio.state()
    assert_type(state, AudioState)
    assert_type(state.radio, RadioState | None)
    assert_type(state.app, AudioGroupState | None)
    assert_type(state.alert, AudioGroupState | None)
    assert_type(state.stations, list[RadioStation] | None)
    if state.radio is not None and state.radio.playing:
        return state.radio.station
    return None


async def read_the_audio_state_of_async_clock(clock: AsyncAwtrixClient) -> str | None:
    state = await clock.audio.state()
    assert_type(state, AudioState)
    if state.radio is not None and state.radio.playing:
        return state.radio.station
    return None


def list_the_names_of_the_stations(clock: AwtrixClient) -> list[str | None]:
    stations = clock.audio.state().stations or []
    return [station.name for station in stations]


def read_the_stations(clock: AwtrixClient) -> list[RadioStation]:
    stations = clock.audio.stations.get()
    assert_type(stations, list[RadioStation])
    return stations


async def read_the_stations_of_async_clock(
    clock: AsyncAwtrixClient,
) -> list[RadioStation]:
    stations = await clock.audio.stations.get()
    assert_type(stations, list[RadioStation])
    return stations


def add_a_station(clock: AwtrixClient) -> None:
    stations = clock.audio.stations.get()
    stations.append(RadioStation(name="Example", url="http://radio.example.invalid/"))
    clock.audio.stations.replace(stations)
    clock.audio.stations.replace((RadioStation(name="One", url="http://one.invalid/"),))


async def clear_the_stations_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.audio.stations.replace([])
    await clock.audio.stations.replace(await clock.audio.stations.get())


def replace_the_stations_with_a_text(clock: AwtrixClient) -> None:
    clock.audio.stations.replace("stations")  # type: ignore[arg-type]


def replace_the_stations_with_a_dict(clock: AwtrixClient) -> None:
    clock.audio.stations.replace([{"name": "A", "url": "u"}])  # type: ignore[list-item]


def list_the_melodies(clock: AwtrixClient) -> list[str]:
    melodies = clock.audio.melodies.list()
    assert_type(melodies, MelodyList)
    assert_type(melodies.melodies, list[Melody])
    assert_type(melodies.used_bytes, int | None)
    return [melody.name for melody in melodies.melodies if melody.name is not None]


async def list_the_melodies_of_async_clock(clock: AsyncAwtrixClient) -> int | None:
    melodies = await clock.audio.melodies.list()
    first = melodies.melodies[0] if melodies.melodies else None
    assert_type(first, Melody | None)
    return first.size_bytes if first is not None else melodies.total_bytes


def save_and_delete_a_melody(clock: AwtrixClient) -> bool:
    created = clock.audio.melodies.save("doorbell", "d=4,o=5,b=100:e,c")
    assert_type(created, bool)
    assert_type(clock.audio.melodies.delete("doorbell"), None)
    return created


async def save_and_delete_a_melody_of_async_clock(clock: AsyncAwtrixClient) -> bool:
    created = await clock.audio.melodies.save("doorbell", "d=4,o=5,b=100:e,c")
    assert_type(created, bool)
    assert_type(await clock.audio.melodies.delete("doorbell"), None)
    return created


def save_a_melody_with_a_number_as_its_name(clock: AwtrixClient) -> None:
    clock.audio.melodies.save(5, "d=4,o=5,b=100:e")  # type: ignore[arg-type]


def save_a_melody_with_a_list_as_its_text(clock: AwtrixClient) -> None:
    clock.audio.melodies.save("doorbell", ["d=4,o=5,b=100:e"])  # type: ignore[arg-type]


def delete_a_melody_without_a_name(clock: AwtrixClient) -> None:
    clock.audio.melodies.delete(None)  # type: ignore[arg-type]


def list_the_mp3_files(clock: AwtrixClient) -> list[str]:
    mp3s = clock.audio.mp3.list()
    assert_type(mp3s, Mp3List)
    assert_type(mp3s.files, list[Mp3File])
    assert_type(mp3s.used_bytes, int | None)
    return [file.name for file in mp3s.files if file.name is not None]


async def list_the_mp3_files_of_async_clock(clock: AsyncAwtrixClient) -> int | None:
    mp3s = await clock.audio.mp3.list()
    assert_type(mp3s.scripts is None, bool)
    return mp3s.total_bytes


def upload_rename_and_delete_an_mp3_file(clock: AwtrixClient, folder: Path) -> None:
    assert_type(clock.audio.mp3.upload(folder / "ding.mp3"), None)
    clock.audio.mp3.upload(str(folder / "ding.mp3"), "ding")
    clock.audio.mp3.upload(b"\xff\xfb\x90\x00", "raw")
    clock.audio.mp3.upload(bytearray(b"\xff\xfb"), name="array")
    clock.audio.mp3.upload(memoryview(b"\xff\xfb"), name="view")
    assert_type(clock.audio.mp3.rename("ding", "bell"), None)
    assert_type(clock.audio.mp3.delete("bell"), None)


async def upload_rename_and_delete_an_mp3_file_of_async_clock(
    clock: AsyncAwtrixClient, folder: Path
) -> None:
    await clock.audio.mp3.upload(folder / "ding.mp3")
    await clock.audio.mp3.upload(b"\xff\xfb\x90\x00", "raw")
    await clock.audio.mp3.rename("ding", "bell")
    await clock.audio.mp3.delete("bell")


def upload_an_mp3_file_from_a_number(clock: AwtrixClient) -> None:
    clock.audio.mp3.upload(5, "ding")  # type: ignore[arg-type]


def delete_an_mp3_file_with_a_number_as_its_name(clock: AwtrixClient) -> None:
    clock.audio.mp3.delete(5)  # type: ignore[arg-type]


def list_the_files(clock: AwtrixClient) -> list[str]:
    files = clock.files.list("/MELODIES")
    assert_type(files, FileList)
    assert_type(files.files, list[StoredFile])
    assert_type(files.used_bytes, int | None)
    assert_type(clock.files.list(), FileList)
    return [file.name for file in files.files if file.name is not None]


async def list_the_files_of_async_clock(clock: AsyncAwtrixClient) -> int | None:
    files = await clock.files.list()
    assert_type(files.files, list[StoredFile])
    return files.total_bytes


def upload_and_delete_files(clock: AwtrixClient, folder: Path) -> None:
    assert_type(clock.files.upload(folder / "a.gif"), None)
    clock.files.upload(str(folder / "a.gif"), "/PALETTES")
    clock.files.upload(b"GIF89a", "/ICONS", "raw.gif")
    clock.files.upload(bytearray(b"GIF89a"), filename="array.gif")
    clock.files.upload(memoryview(b"GIF89a"), directory="/MP3", filename="view.mp3")
    assert_type(clock.files.delete("/ICONS/a.gif"), None)


async def upload_and_delete_files_of_async_clock(
    clock: AsyncAwtrixClient, folder: Path
) -> None:
    await clock.files.upload(folder / "a.gif")
    await clock.files.upload(b"GIF89a", "/ICONS", "raw.gif")
    await clock.files.delete("/ICONS/a.gif")


def upload_a_file_from_a_number(clock: AwtrixClient) -> None:
    clock.files.upload(5, "/ICONS", "a.gif")  # type: ignore[arg-type]


def delete_a_file_with_a_number_as_its_path(clock: AwtrixClient) -> None:
    clock.files.delete(5)  # type: ignore[arg-type]


def download_files(clock: AwtrixClient) -> int:
    icon = clock.files.download("/ICONS/a.gif")
    assert_type(icon, bytes)
    return len(icon) + len(clock.files.download("/radio.json"))


async def download_files_of_async_clock(clock: AsyncAwtrixClient) -> bytes:
    data = await clock.files.download("/SCRIPTS/clock/ding.mp3")
    assert_type(data, bytes)
    return data


def download_a_file_with_a_number_as_its_path(clock: AwtrixClient) -> None:
    clock.files.download(5)  # type: ignore[arg-type]


def rename_icons_and_manage_their_links(clock: AwtrixClient) -> list[str]:
    assert_type(clock.icons.rename("old.gif", "new.gif"), None)
    origins = clock.icons.origins()
    assert_type(origins, list[IconOrigin])
    assert_type(
        clock.icons.set_origin("a.gif", "https://h/icons/", "a", "0" * 64), None
    )
    assert_type(clock.icons.delete_origin("a.gif"), None)
    return [origin.name for origin in origins if origin.name is not None]


async def rename_icons_of_async_clock(clock: AsyncAwtrixClient) -> str | None:
    await clock.icons.rename("old.gif", "new.gif")
    origins = await clock.icons.origins()
    assert_type(origins, list[IconOrigin])
    await clock.icons.set_origin("a.gif", "https://h/icons/", "a", "0" * 64)
    await clock.icons.delete_origin("a.gif")
    return origins[0].sha256 if origins else None


def read_the_source_of_a_script(clock: AwtrixClient) -> str:
    source = clock.scripts.source("clock")
    assert_type(source, str)
    return source


async def read_the_source_of_a_script_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> str:
    source = await clock.scripts.source("clock")
    assert_type(source, str)
    return source


def read_the_source_of_a_script_with_a_number_as_its_name(clock: AwtrixClient) -> None:
    clock.scripts.source(5)  # type: ignore[arg-type]


def install_a_script_and_check_its_result(clock: AwtrixClient) -> ScriptResult:
    result = clock.scripts.install("clock", "return nil")
    assert_type(result, ScriptResult)
    assert_type(result.error, ScriptErrorInfo | None)
    assert_type(result.raise_for_error(), None)
    return result


async def install_a_script_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> ScriptResult:
    result = await clock.scripts.install("clock", "return nil")
    assert_type(result, ScriptResult)
    return result


def install_a_script_from_bytes(clock: AwtrixClient) -> None:
    clock.scripts.install("clock", b"return nil")  # type: ignore[arg-type]


def update_a_script_only_if_it_has_not_changed(clock: AwtrixClient) -> None:
    assert_type(clock.scripts.update("clock", "return nil", expected_source="a"), None)
    assert_type(clock.scripts.update("clock", "return nil", expected_source=None), None)


async def update_a_script_with_the_async_client(clock: AsyncAwtrixClient) -> None:
    assert_type(
        await clock.scripts.update("clock", "return nil", expected_source=None), None
    )


def update_a_script_without_the_expected_source(clock: AwtrixClient) -> None:
    clock.scripts.update("clock", "return nil")  # type: ignore[call-arg]
    clock.scripts.update("clock", "return nil", "a")  # type: ignore[call-arg]


def update_a_script_from_bytes(clock: AwtrixClient) -> None:
    clock.scripts.update("clock", b"return nil", expected_source=None)  # type: ignore[arg-type]
    clock.scripts.update("clock", "return nil", expected_source=b"a")  # type: ignore[arg-type]


def read_the_settings_of_a_script(clock: AwtrixClient) -> ScriptConfig:
    config = clock.scripts.config("clock")
    assert_type(config, ScriptConfig)
    assert_type(config.fields, list[ScriptConfigField])
    assert_type(config.warnings, list[str])
    assert_type(config.field("who"), ScriptConfigField)
    assert_type(config.field("who").value, JsonValue)
    assert_type(config.field("who").hint, str | None)
    assert_type(config.field("every").min, int | float | None)
    assert_type(config.field("mode").options, list[str] | None)
    assert_type(config.field("tint").value_as_color(), Color)
    return config


async def read_the_settings_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> ScriptConfig:
    config = await clock.scripts.config("clock")
    assert_type(config, ScriptConfig)
    return config


def read_the_settings_of_a_script_with_a_number_as_its_name(
    clock: AwtrixClient,
) -> None:
    clock.scripts.config(5)  # type: ignore[arg-type]


def change_the_settings_of_a_script_and_check_its_result(
    clock: AwtrixClient,
) -> ScriptResult:
    result = clock.scripts.update_config(
        "clock", {"who": "Ada", "on": True, "every": 5, "tint": Color(0, 255, 0)}
    )
    assert_type(result, ScriptResult)
    assert_type(result.error, ScriptErrorInfo | None)
    assert_type(result.raise_for_error(), None)
    clock.scripts.update_config(name="clock", changes={"glow": Hsv(0, 0, 100)})
    return result


async def change_the_settings_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> ScriptResult:
    result = await clock.scripts.update_config("clock", {"who": "Ada"})
    assert_type(result, ScriptResult)
    return result


def change_the_settings_of_a_script_with_wrong_arguments(clock: AwtrixClient) -> None:
    clock.scripts.update_config("clock")  # type: ignore[call-arg]
    clock.scripts.update_config("clock", ["who"])  # type: ignore[arg-type]
    clock.scripts.update_config(5, {"who": "Ada"})  # type: ignore[arg-type]


def read_the_data_of_a_script(clock: AwtrixClient) -> dict[str, JsonValue]:
    data = clock.scripts.data("clock")
    assert_type(data, dict[str, JsonValue])
    assert_type(data["unl"], JsonValue)
    return data


async def read_the_data_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> dict[str, JsonValue]:
    data = await clock.scripts.data("clock")
    assert_type(data, dict[str, JsonValue])
    return data


def read_the_data_of_a_script_with_a_number_as_its_name(clock: AwtrixClient) -> None:
    clock.scripts.data(5)  # type: ignore[arg-type]


def change_the_data_of_a_script_and_check_its_result(
    clock: AwtrixClient,
) -> ScriptResult:
    result = clock.scripts.update_data(
        "clock", {"unl": 7, "best": [12, 40, 9, 0], "gone": None, "on": True}
    )
    assert_type(result, ScriptResult)
    assert_type(result.error, ScriptErrorInfo | None)
    assert_type(result.raise_for_error(), None)
    clock.scripts.update_data(name="clock", changes={"nested": {"a": [1.5, "x"]}})
    return result


async def change_the_data_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> ScriptResult:
    result = await clock.scripts.update_data("clock", {"unl": 7})
    assert_type(result, ScriptResult)
    return result


def change_the_data_of_a_script_with_wrong_arguments(clock: AwtrixClient) -> None:
    clock.scripts.update_data("clock")  # type: ignore[call-arg]
    clock.scripts.update_data("clock", ["unl"])  # type: ignore[arg-type]
    clock.scripts.update_data(5, {"unl": 7})  # type: ignore[arg-type]


def read_the_values_that_scripts_share(clock: AwtrixClient) -> list[SharedValue]:
    values = clock.scripts.shared()
    assert_type(values, list[SharedValue])
    assert_type(values[0].owner, str)
    assert_type(values[0].key, str)
    assert_type(values[0].type, str)
    assert_type(values[0].value, bool | int | float | str | None)
    assert_type(values[0].age_ms, int)
    return values


async def read_the_shared_values_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> list[SharedValue]:
    values = await clock.scripts.shared()
    assert_type(values, list[SharedValue])
    return values


def read_the_shared_values_with_an_argument(clock: AwtrixClient) -> None:
    clock.scripts.shared("weather")  # type: ignore[call-arg]


def list_the_sounds_of_a_script(clock: AwtrixClient) -> ScriptSoundList:
    sounds = clock.scripts.sounds.list("clock")
    assert_type(sounds, ScriptSoundList)
    assert_type(sounds.files, list[ScriptSound])
    assert_type(sounds.files[0].name, str | None)
    assert_type(sounds.files[0].size, int | None)
    assert_type(sounds.files[0].sha256, str | None)
    assert_type(sounds.used_bytes, int | None)
    assert_type(sounds.total_bytes, int | None)
    return sounds


async def list_the_sounds_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> ScriptSoundList:
    sounds = await clock.scripts.sounds.list("clock")
    assert_type(sounds, ScriptSoundList)
    return sounds


def store_and_delete_the_sounds_of_a_script(clock: AwtrixClient, folder: Path) -> None:
    assert_type(clock.scripts.sounds.upload("clock", folder / "boost.mp3"), None)
    clock.scripts.sounds.upload("clock", str(folder / "boost.mp3"), "boost")
    clock.scripts.sounds.upload("clock", b"ID3", "raw")
    clock.scripts.sounds.upload("clock", bytearray(b"ID3"), sound="array")
    clock.scripts.sounds.upload("clock", memoryview(b"ID3"), sound="view")
    assert_type(clock.scripts.sounds.delete("clock", "boost"), None)
    assert_type(clock.scripts.sounds.delete_all("clock"), None)


async def store_and_delete_the_sounds_with_the_async_client(
    clock: AsyncAwtrixClient, folder: Path
) -> None:
    await clock.scripts.sounds.upload("clock", folder / "boost.mp3")
    await clock.scripts.sounds.upload("clock", b"ID3", "raw")
    assert_type(await clock.scripts.sounds.delete("clock", "boost"), None)
    assert_type(await clock.scripts.sounds.delete_all("clock"), None)


def use_the_sounds_of_a_script_with_wrong_arguments(clock: AwtrixClient) -> None:
    clock.scripts.sounds.list(5)  # type: ignore[arg-type]
    clock.scripts.sounds.list()  # type: ignore[call-arg]
    clock.scripts.sounds.upload("clock")  # type: ignore[call-arg]
    clock.scripts.sounds.upload("clock", 5, "boost")  # type: ignore[arg-type]
    clock.scripts.sounds.upload("clock", b"ID3", 5)  # type: ignore[arg-type]
    clock.scripts.sounds.delete("clock")  # type: ignore[call-arg]
    clock.scripts.sounds.delete("clock", 5)  # type: ignore[arg-type]
    clock.scripts.sounds.delete_all()  # type: ignore[call-arg]
    clock.scripts.sounds.delete_all(5)  # type: ignore[arg-type]


def remove_a_script(clock: AwtrixClient) -> None:
    assert_type(clock.scripts.remove("clock"), None)
    assert_type(clock.scripts.remove("clock", sounds=False), None)


async def remove_a_script_with_the_async_client(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.scripts.remove("clock"), None)
    assert_type(await clock.scripts.remove("clock", sounds=True), None)


def remove_a_script_with_wrong_arguments(clock: AwtrixClient) -> None:
    clock.scripts.remove()  # type: ignore[call-arg]
    clock.scripts.remove(5)  # type: ignore[arg-type]
    clock.scripts.remove("clock", False)  # type: ignore[call-arg]
    clock.scripts.remove("clock", sounds="yes")  # type: ignore[arg-type]


def rename_an_icon_with_a_number_as_its_name(clock: AwtrixClient) -> None:
    clock.icons.rename(5, "b.gif")  # type: ignore[arg-type]
    clock.icons.set_origin("a.gif", "h", "a", None)  # type: ignore[arg-type]


def play_sounds(clock: AwtrixClient) -> None:
    clock.audio.play("ding")
    clock.audio.play(Sound.rtttl("d:d=4,o=5,b=120:c,e,g", loop=True))
    clock.audio.play(Sound.station("Example"))
    clock.audio.play(["ding", Sound.track(1)])
    clock.audio.play(("ding", Sound.speech("hello")))
    sounds: list[str | Sound] = ["ding"]
    clock.audio.play(sounds)


async def play_sounds_on_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.audio.play("ding")
    await clock.audio.play([Sound.file("ding"), "chime"])


def stop_sounds(clock: AwtrixClient) -> None:
    clock.audio.stop()
    clock.audio.stop(None)
    clock.audio.stop("alert")
    clock.audio.stop(group="radio")


async def stop_sounds_on_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.audio.stop()
    await clock.audio.stop("app")


def play_nothing(clock: AwtrixClient) -> None:
    clock.audio.play(None)  # type: ignore[arg-type]


def play_a_number(clock: AwtrixClient) -> None:
    clock.audio.play(5)  # type: ignore[arg-type]


def stop_a_group_that_is_unknown(clock: AwtrixClient) -> None:
    clock.audio.stop("everything")  # type: ignore[arg-type]


def stop_with_a_bool(clock: AwtrixClient) -> None:
    clock.audio.stop(True)  # type: ignore[arg-type]


def set_overlays(clock: AwtrixClient) -> None:
    clock.display.set_overlay("storm")
    clock.display.set_overlay(overlay="frost", speed=2, blend=False)
    clock.display.set_overlay(speed=1.5)
    clock.display.set_overlay(None)
    clock.display.set_overlay("", palette=None)


async def set_overlays_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.display.set_overlay("storm")
    await clock.display.set_overlay(overlay="frost", speed=2, blend=False)
    await clock.display.set_overlay(speed=1.5)
    await clock.display.set_overlay(None)
    await clock.display.set_overlay("", palette=None)


def set_palettes(clock: AwtrixClient) -> None:
    texts: list[str] = ["#102030", "405060"]
    colors: list[Color] = [Color(1, 2, 3), Color(4, 5, 6)]
    packed = (0x102030, 0x405060)
    stops: list[PaletteStop] = [PaletteStop(color="#102030", pos=0)]
    clock.display.set_overlay(palette="Ocean")
    clock.display.set_overlay(palette=texts)
    clock.display.set_overlay(palette=colors)
    clock.display.set_overlay(palette=packed)
    clock.display.set_overlay(palette=[Hsv(10, 20, 30), (1, 2, 3), [4, 5, 6]])
    clock.display.set_overlay(palette=stops)
    clock.display.set_overlay(palette=tuple(stops))
    clock.display.set_overlay(
        palette=[
            PaletteStop(color="#102030", pos=0),
            PaletteStop(color=Hsv(1, 2, 3), pos=100),
        ]
    )


async def set_palettes_of_async_clock(clock: AsyncAwtrixClient) -> None:
    texts: list[str] = ["#102030", "405060"]
    colors: list[Color] = [Color(1, 2, 3), Color(4, 5, 6)]
    packed = (0x102030, 0x405060)
    stops: list[PaletteStop] = [PaletteStop(color="#102030", pos=0)]
    await clock.display.set_overlay(palette="Ocean")
    await clock.display.set_overlay(palette=texts)
    await clock.display.set_overlay(palette=colors)
    await clock.display.set_overlay(palette=packed)
    await clock.display.set_overlay(palette=[Hsv(10, 20, 30), (1, 2, 3), [4, 5, 6]])
    await clock.display.set_overlay(palette=stops)
    await clock.display.set_overlay(palette=tuple(stops))
    await clock.display.set_overlay(
        palette=[
            PaletteStop(color="#102030", pos=0),
            PaletteStop(color=Hsv(1, 2, 3), pos=100),
        ]
    )


def change_overlay(
    clock: AwtrixClient,
    overlay: str | Unset | None = UNSET,
    speed: float | Unset = UNSET,
    palette: PaletteValue | Unset | None = UNSET,
    blend: bool | Unset = UNSET,
) -> None:
    clock.display.set_overlay(overlay, speed=speed, palette=palette, blend=blend)


async def change_overlay_of_async_clock(
    clock: AsyncAwtrixClient,
    overlay: str | Unset | None = UNSET,
    speed: float | Unset = UNSET,
    palette: PaletteValue | Unset | None = UNSET,
    blend: bool | Unset = UNSET,
) -> None:
    await clock.display.set_overlay(overlay, speed=speed, palette=palette, blend=blend)


def restore_overlay(clock: AwtrixClient, state: DisplayState) -> None:
    settings = state.overlay_settings
    if settings is None or settings.speed is None or settings.blend is None:
        return
    clock.display.set_overlay(
        state.overlay,
        speed=settings.speed,
        palette=settings.palette,
        blend=settings.blend,
    )


async def restore_overlay_of_async_clock(
    clock: AsyncAwtrixClient, state: DisplayState
) -> None:
    settings = state.overlay_settings
    if settings is None or settings.speed is None or settings.blend is None:
        return
    await clock.display.set_overlay(
        state.overlay,
        speed=settings.speed,
        palette=settings.palette,
        blend=settings.blend,
    )


def set_moodlights(clock: AwtrixClient) -> None:
    clock.display.set_moodlight(color="#2468AC")
    clock.display.set_moodlight(color=Color(160, 80, 16), brightness=70)
    clock.display.set_moodlight(color=Hsv(200, 80, 100))
    clock.display.set_moodlight(color=(16, 192, 64), brightness=0)
    clock.display.set_moodlight(color=0x123456)
    clock.display.set_moodlight(kelvin=3500)
    clock.display.set_moodlight(kelvin=5200, brightness=15)
    clock.display.set_moodlight(brightness=70)
    clock.display.clear_moodlight()


async def set_moodlights_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.display.set_moodlight(color="#2468AC")
    await clock.display.set_moodlight(color=Color(160, 80, 16), brightness=70)
    await clock.display.set_moodlight(color=Hsv(200, 80, 100))
    await clock.display.set_moodlight(color=(16, 192, 64), brightness=0)
    await clock.display.set_moodlight(color=0x123456)
    await clock.display.set_moodlight(kelvin=3500)
    await clock.display.set_moodlight(kelvin=5200, brightness=15)
    await clock.display.set_moodlight(brightness=70)
    await clock.display.clear_moodlight()


def change_moodlight(
    clock: AwtrixClient,
    color: ColorValue | None = None,
    kelvin: int | None = None,
    brightness: int | None = None,
) -> None:
    clock.display.set_moodlight(color=color, kelvin=kelvin, brightness=brightness)


async def change_moodlight_of_async_clock(
    clock: AsyncAwtrixClient,
    color: ColorValue | None = None,
    kelvin: int | None = None,
    brightness: int | None = None,
) -> None:
    await clock.display.set_moodlight(color=color, kelvin=kelvin, brightness=brightness)


def restore_moodlight(clock: AwtrixClient, state: DisplayState) -> None:
    light = state.moodlight
    if light is None:
        clock.display.clear_moodlight()
    else:
        clock.display.set_moodlight(color=light.color, brightness=light.brightness)


async def restore_moodlight_of_async_clock(
    clock: AsyncAwtrixClient, state: DisplayState
) -> None:
    light = state.moodlight
    if light is None:
        await clock.display.clear_moodlight()
    else:
        await clock.display.set_moodlight(
            color=light.color, brightness=light.brightness
        )


def doorbell() -> Notification:
    return Notification(
        text="Doorbell",
        icon="1234",
        text_color="#FF0000",
        hold=True,
        name="doorbell",
    )


def send_doorbell(clock: AwtrixClient) -> None:
    clock.notifications.send(
        Notification(
            text="Doorbell",
            icon="1234",
            text_color="#FF0000",
            hold=True,
            name="doorbell",
            sound=Sound.rtttl("d:d=4,o=5,b=120:c,e,g"),
        )
    )
    clock.notifications.dismiss("doorbell")


async def send_doorbell_to_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.notifications.send(
        Notification(
            text="Doorbell",
            icon="1234",
            text_color="#FF0000",
            hold=True,
            name="doorbell",
            sound=Sound.rtttl("d:d=4,o=5,b=120:c,e,g"),
        )
    )
    await clock.notifications.dismiss("doorbell")


def dismiss_notifications(clock: AwtrixClient) -> None:
    clock.notifications.dismiss()
    clock.notifications.dismiss(name=None)


async def dismiss_notifications_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.notifications.dismiss()
    await clock.notifications.dismiss(name=None)


def weather_app() -> PushedApp:
    return PushedApp(
        text="21 C",
        icon="1234",
        text_color="#00FF00",
        lifetime_ms=timedelta(minutes=5),
        lifetime_expiry="mark",
    )


def push_weather(clock: AwtrixClient) -> None:
    clock.apps.push("weather", weather_app())
    clock.apps.push("clouds", PushedApp(text="Cloudy", lifetime_ms=60_000))
    clock.apps.delete("weather")


async def push_weather_to_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.apps.push("weather", weather_app())
    await clock.apps.push("clouds", PushedApp(text="Cloudy", lifetime_ms=60_000))
    await clock.apps.delete("weather")


def keep_pushed_apps(clock: AwtrixClient) -> RepushResult:
    keeper = PushedAppKeeper(clock)
    assert_type(keeper.push("weather", weather_app()), None)
    assert_type(
        keeper.push_many("stocks", [PushedApp(text="A"), PushedApp(text="B")]), None
    )
    assert_type(keeper.delete("weather"), None)
    assert_type(keeper.names(), tuple[str, ...])
    assert_type(keeper.forget("stocks"), None)
    assert_type(keeper.clear(), None)
    assert_type(
        keeper.send(Notification(text="Door", hold=True, name="door", sound="ding")),
        None,
    )
    assert_type(keeper.dismiss("door"), None)
    assert_type(keeper.dismiss(), None)
    assert_type(keeper.reboot(), RepushResult)
    assert_type(
        keeper.reboot(timeout=60.0, interval=0.5, wait_for_offline=3), RepushResult
    )
    assert_type(keeper.repush(only_missing=True), RepushResult)
    try:
        return keeper.repush()
    except RepushError as error:
        assert_type(error.result, RepushResult)
        assert_type(error.result.pushed, int)
        assert_type(error.result.failed, int)
        assert_type(error.result.expired, int)
        assert_type(error.result.skipped, int)
        assert_type(error.result.unsent, int)
        assert_type(error.result.aborted, bool)
        assert_type(error.result.failed_names, tuple[str, ...])
        return error.result


async def keep_pushed_apps_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> RepushResult:
    keeper = AsyncPushedAppKeeper(clock)
    assert_type(await keeper.push("weather", weather_app()), None)
    assert_type(await keeper.push_many("stocks", [PushedApp(text="A")]), None)
    assert_type(await keeper.delete("weather"), None)
    assert_type(keeper.names(), tuple[str, ...])
    assert_type(keeper.forget("stocks"), None)
    assert_type(keeper.clear(), None)
    assert_type(
        await keeper.send(Notification(text="Door", hold=True, name="door")), None
    )
    assert_type(await keeper.dismiss("door"), None)
    assert_type(await keeper.reboot(interval=0.1), RepushResult)
    assert_type(await keeper.repush(only_missing=True), RepushResult)
    return await keeper.repush()


def keep_pushed_apps_with_the_wrong_types(
    clock: AwtrixClient, async_clock: AsyncAwtrixClient
) -> None:
    PushedAppKeeper(async_clock)  # type: ignore[arg-type]
    AsyncPushedAppKeeper(clock)  # type: ignore[arg-type]
    keeper = PushedAppKeeper(clock)
    keeper.push("weather", "21 C")  # type: ignore[arg-type]
    keeper.push_many("stocks", PushedApp(text="A"))  # type: ignore[arg-type]
    keeper.delete(5)  # type: ignore[arg-type]
    keeper.send(PushedApp(text="A"))  # type: ignore[arg-type]
    keeper.dismiss(5)  # type: ignore[arg-type]
    keeper.repush(True)  # type: ignore[call-arg]
    keeper.repush(only_missing=1)  # type: ignore[arg-type]
    keeper.reboot(60.0)  # type: ignore[call-arg]
    keeper.reboot(interval="1")  # type: ignore[arg-type]


def switch_apps(clock: AwtrixClient) -> None:
    clock.apps.show("weather")
    clock.apps.show("weather", fast=True)
    clock.apps.show("Time", True)
    clock.apps.next()
    clock.apps.previous()


async def switch_apps_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.apps.show("weather")
    await clock.apps.show("weather", fast=True)
    await clock.apps.show("Time", True)
    await clock.apps.next()
    await clock.apps.previous()


def arrange_apps(clock: AwtrixClient) -> None:
    clock.apps.set_order(["a"], ["b"])
    clock.apps.set_order(["a"])
    clock.apps.set_order(["a"], order=None)
    clock.apps.set_order(disabled=[], order=[])
    clock.apps.set_order(("a", "b"), ("c",))
    clock.apps.set_enabled("weather", False)
    clock.apps.set_enabled("Date", enabled=True)
    assert_type(clock.apps.set_order(["a"]), None)
    assert_type(clock.apps.set_enabled("weather", True), None)


async def arrange_apps_of_async_clock(clock: AsyncAwtrixClient) -> None:
    await clock.apps.set_order(["a"], ["b"])
    await clock.apps.set_order(["a"])
    await clock.apps.set_order(["a"], order=None)
    await clock.apps.set_order(disabled=[], order=[])
    await clock.apps.set_order(("a", "b"), ("c",))
    await clock.apps.set_enabled("weather", False)
    await clock.apps.set_enabled("Date", enabled=True)
    assert_type(await clock.apps.set_order(["a"]), None)
    assert_type(await clock.apps.set_enabled("weather", True), None)


def show_settings_of_a_built_in_app(clock: AwtrixClient) -> list[str]:
    config = clock.apps.builtin_config("Time")
    assert_type(config, BuiltinAppConfig)
    assert_type(config.fields, list[BuiltinAppField])
    assert_type(config.warnings, list[str])
    one = config.field("weekdayBar.show")
    assert_type(one, BuiltinAppField)
    assert_type(one.path, list[str])
    assert_type(one.value, JsonValue)
    colors = []
    for field in config.fields:
        assert_type(field.key, str)
        assert_type(field.nullable, bool | None)
        if field.type == "color":
            assert_type(field.value_as_color(), Color | None)
            assert_type(field.default_as_color(), Color | None)
            colors.append(field.key)
    return colors


async def show_settings_of_a_built_in_app_of_async_clock(
    clock: AsyncAwtrixClient,
) -> list[str]:
    config = await clock.apps.builtin_config("Time")
    assert_type(config, BuiltinAppConfig)
    assert_type(config.fields, list[BuiltinAppField])
    one = config.field("weekdayBar.show")
    assert_type(one, BuiltinAppField)
    return [field.key for field in config.fields if field.type == "color"]


def change_settings_of_a_built_in_app(clock: AwtrixClient) -> None:
    changes: dict[str, object] = {
        "time24h": False,
        "timeMode": 2,
        "timeSeparatorMode": "blink",
        "timeColor": Color(255, 0, 0),
        "calendarHeaderColor": Hsv(120, 100, 50),
        "calendarTextColor": "#00FF00",
        "calendarBodyColor": None,
        "weekdayBar.show": True,
        "weekdayBar": {"weekendDays": ["saturday"], "activeColor": 0xFF0000},
    }
    result = clock.apps.update_builtin_config("Time", changes)
    assert_type(result, ConfigWriteResult)
    assert_type(result.ok, bool)
    assert_type(result.name, str)
    result.raise_for_error()
    clock.apps.update_builtin_config("Date", {"dateShowWeekday": True})
    clock.apps.update_builtin_config(name="Date", changes={"dateColor": None})
    assert_type(clock.apps.update_builtin_config("Time", {"a": 1}), ConfigWriteResult)


async def change_settings_of_a_built_in_app_of_async_clock(
    clock: AsyncAwtrixClient,
) -> None:
    changes: dict[str, object] = {"time24h": False, "weekdayBar.show": True}
    result = await clock.apps.update_builtin_config("Time", changes)
    assert_type(result, ConfigWriteResult)
    result.raise_for_error()
    await clock.apps.update_builtin_config("Date", {"dateShowWeekday": True})
    await clock.apps.update_builtin_config(name="Date", changes={"dateColor": None})
    assert_type(
        await clock.apps.update_builtin_config("Time", {"a": 1}), ConfigWriteResult
    )


def read_the_settings(clock: AwtrixClient) -> str:
    settings = clock.settings.get()
    assert_type(settings, Settings)
    assert_type(settings.auto_transition, bool | None)
    assert_type(settings.brightness, int | None)
    assert_type(settings.gamma, float | None)
    assert_type(settings.transition_effect, str | None)
    assert_type(settings.text_color, Color | None)
    assert_type(settings.time_color, Color | None)
    assert_type(settings.time_24h, bool | None)
    assert_type(settings.scroll, ScrollSettings | None)
    assert_type(settings.weekday_bar, WeekdayBar | None)
    assert_type(settings.date_weekday_bar, WeekdayBar | None)
    assert_type(settings.model_extra, dict[str, Any] | None)
    assert_type(settings.model_fields_set, set[str])
    if settings.scroll is not None:
        assert_type(settings.scroll.hold_ms, int | None)
        assert_type(settings.scroll.mode, str | None)
    if settings.weekday_bar is not None:
        assert_type(settings.weekday_bar.weekend_days, list[str] | None)
        assert_type(settings.weekday_bar.active_color, Color | None)
    switches = {name: value for name, value in settings if isinstance(value, bool)}
    assert_type(switches, dict[str, bool])
    if settings.auto_transition is True:
        return "rotating"
    if settings.auto_transition is False:
        return "still"
    return "unknown"


async def read_the_settings_of_async_clock(clock: AsyncAwtrixClient) -> bool | None:
    settings = await clock.settings.get()
    assert_type(settings, Settings)
    assert_type(settings.auto_transition, bool | None)
    assert_type(settings.text_color, Color | None)
    assert_type(settings.scroll, ScrollSettings | None)
    assert_type(settings.weekday_bar, WeekdayBar | None)
    assert_type(settings.model_extra, dict[str, Any] | None)
    return settings.auto_transition


def change_the_settings(clock: AwtrixClient) -> Settings:
    # A list of day names that is a variable of type list[str] is refused by mypy
    # for weekend_days, as it is not a list of the literal day names. The type
    # is checked at run time: a bare "sunday" and a day that does not exist are
    # refused there.
    update = SettingsUpdate(
        brightness=120,
        gamma=2,
        text_color="#00FF00",
        calendar_header_color=Color(255, 0, 0),
        calendar_text_color=Hsv(0, 100, 100),
        calendar_body_color=0xFFFFFF,
        time_color=None,
        color_tint=Color(1, 2, 3),
        app_duration_ms=timedelta(seconds=7),
        transition_duration_ms=500,
        transition_direction="reverse",
        date_order="yearMonthDay",
        scroll="loop",
        weekday_bar=WeekdayBarUpdate(
            show=True, weekend_days=["saturday", "sunday"], active_color="#fff"
        ),
        date_weekday_bar=WeekdayBarUpdate(start_on_monday=False),
    )
    assert_type(update, SettingsUpdate)
    assert_type(update.time_color, ColorValue | None)
    assert_type(update.scroll, ScrollMode | Scroll | None)
    assert_type(update.weekday_bar, WeekdayBarUpdate | None)
    update.scroll = Scroll(mode="bounce", speed=50, hold_ms=timedelta(seconds=1))
    update.time_color = None
    changed = clock.settings.update(update)
    assert_type(changed, Settings)
    return changed


async def change_the_settings_of_async_clock(clock: AsyncAwtrixClient) -> Settings:
    update = SettingsUpdate(uppercase=False, scroll=Scroll(speed=80))
    changed = await clock.settings.update(update)
    assert_type(changed, Settings)
    return changed


def reset_the_settings(clock: AwtrixClient) -> None:
    assert_type(clock.settings.reset(confirm=True), None)
    assert_type(clock.settings.reset(), None)


async def reset_the_settings_of_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.settings.reset(confirm=True), None)
    assert_type(await clock.settings.reset(), None)


def reset_the_settings_with_a_positional_confirmation(clock: AwtrixClient) -> None:
    clock.settings.reset(True)  # type: ignore[call-arg]


async def reset_the_settings_of_async_clock_with_a_positional_confirmation(
    clock: AsyncAwtrixClient,
) -> None:
    await clock.settings.reset(True)  # type: ignore[call-arg]


def reset_the_settings_with_a_number(clock: AwtrixClient) -> None:
    clock.settings.reset(confirm=1)  # type: ignore[arg-type]


def reset_the_clock_to_its_factory_state(clock: AwtrixClient) -> None:
    assert_type(clock.maintenance.factory_reset(confirm=True), None)
    assert_type(clock.maintenance.factory_reset(), None)


async def reset_the_async_clock_to_its_factory_state(
    clock: AsyncAwtrixClient,
) -> None:
    assert_type(await clock.maintenance.factory_reset(confirm=True), None)
    assert_type(await clock.maintenance.factory_reset(), None)


def reset_the_clock_with_a_positional_confirmation(clock: AwtrixClient) -> None:
    clock.maintenance.factory_reset(True)  # type: ignore[call-arg]


async def reset_the_async_clock_with_a_positional_confirmation(
    clock: AsyncAwtrixClient,
) -> None:
    await clock.maintenance.factory_reset(True)  # type: ignore[call-arg]


def reset_the_clock_with_a_number(clock: AwtrixClient) -> None:
    clock.maintenance.factory_reset(confirm=1)  # type: ignore[arg-type]


def restore_a_backup(clock: AwtrixClient) -> None:
    result = clock.maintenance.restore("backup.zip", confirm=True)
    assert_type(result, RestoreResult)
    assert_type(result.ok, bool)
    assert_type(result.error, str | None)
    assert_type(result.applied, RestoreApplied)
    assert_type(result.applied.icons, int | None)
    assert_type(result.applied.app_loop, int | None)
    assert_type(result.warnings, list[str])
    assert_type(
        clock.maintenance.restore(Path("backup.zip"), confirm=True), RestoreResult
    )
    assert_type(clock.maintenance.restore(b"PK", confirm=True), RestoreResult)
    assert_type(
        clock.maintenance.restore(bytearray(b"PK"), confirm=True), RestoreResult
    )
    assert_type(
        clock.maintenance.restore(memoryview(b"PK"), confirm=True), RestoreResult
    )
    assert_type(clock.maintenance.restore("backup.zip"), RestoreResult)


def read_a_backup_of_the_library(data: bytes) -> None:
    try:
        backup = Backup.from_bytes(data)
    except BackupFormatError as error:
        assert_type(error.reason, str)
        return
    assert_type(backup.created_at, datetime)
    assert_type(backup.platform, str)
    assert_type(backup.firmware_version, str)
    assert_type(backup.library_version, str)
    assert_type(backup.contains_secrets, bool)
    assert_type(backup.skipped, tuple[BackupSkipped, ...])
    assert_type(backup.warnings, tuple[BackupWarning, ...])
    assert_type(backup.to_bytes(), bytes)
    assert_type(backup.save("backup.zip"), None)
    assert_type(backup.save(Path("backup.zip"), overwrite=True), None)
    assert_type(Backup.load(Path("backup.zip")), Backup)
    assert_type(Backup.load("backup.zip"), Backup)
    kind: BackupKind = backup.skipped[0].kind if backup.skipped else "mp3"
    assert_type(kind, BackupKind)


def export_a_backup_for_the_clock(clock: AwtrixClient, backup: Backup) -> None:
    export = backup.to_firmware_zip()
    assert_type(export, FirmwareExport)
    assert_type(export.data, bytes)
    assert_type(export.categories, tuple[str, ...])
    assert_type(export.warnings, tuple[BackupWarning, ...])
    assert_type(export.contains_secrets, bool)
    assert_type(export.save("backup.zip"), None)
    assert_type(export.save(Path("backup.zip"), overwrite=True), None)
    assert_type(
        backup.to_firmware_zip(
            kinds=["icons", "scripts"], system=True, wifi_password=SecretStr("pw-1")
        ),
        FirmwareExport,
    )
    assert_type(
        backup.to_firmware_zip(system=True, wifi_password="pw-1"), FirmwareExport
    )
    assert_type(clock.maintenance.restore(export.data, confirm=True), RestoreResult)
    backup.to_firmware_zip(["icons"])  # type: ignore[call-arg]
    backup.to_firmware_zip(kinds=["files"])  # type: ignore[list-item]
    export.data = b""  # type: ignore[misc]


def describe_and_restore_a_backup(clock: AwtrixClient, backup: Backup) -> None:
    description = backup.describe()
    assert_type(description, BackupDescription)
    assert_type(description.counts, dict[BackupKind, int])
    assert_type(description.size_bytes, int)
    result = clock.maintenance.restore_backup(backup, dry_run=True)
    assert_type(result, BackupRestoreResult)
    assert_type(result.applied, dict[BackupKind, int])
    assert_type(result.failures, tuple[BackupFailure, ...])
    assert_type(result.login_changed, bool)
    assert_type(
        clock.maintenance.restore_backup(
            Path("backup.zip"), confirm=True, kinds=["icons"], system=True
        ),
        BackupRestoreResult,
    )
    assert_type(
        clock.maintenance.restore_backup("backup.zip", dry_run=True),
        BackupRestoreResult,
    )
    assert_type(
        clock.maintenance.restore_backup(b"PK", dry_run=True), BackupRestoreResult
    )


def a_restore_that_failed(clock: AwtrixClient, backup: Backup) -> None:
    try:
        clock.maintenance.restore_backup(backup, confirm=True)
    except BackupRestoreError as error:
        assert_type(error.result, BackupRestoreResult)
        assert_type(error.result.aborted, bool)
        assert_type(error.result.failures[0].name, str | None)


async def describe_and_restore_a_backup_on_the_async_clock(
    clock: AsyncAwtrixClient, backup: Backup
) -> None:
    assert_type(
        await clock.maintenance.restore_backup(backup, dry_run=True),
        BackupRestoreResult,
    )


def make_a_backup_of_the_clock(clock: AwtrixClient) -> None:
    assert_type(clock.maintenance.create_backup(), Backup)
    assert_type(
        clock.maintenance.create_backup(include_secrets=True, kinds=["settings"]),
        Backup,
    )
    assert_type(clock.maintenance.create_backup(kinds=("icons", "mp3")), Backup)
    clock.maintenance.create_backup(True)  # type: ignore[call-arg]


async def make_a_backup_of_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.maintenance.create_backup(), Backup)
    assert_type(
        await clock.maintenance.create_backup(include_secrets=False, kinds={"mp3"}),
        Backup,
    )


async def restore_a_backup_on_the_async_clock(clock: AsyncAwtrixClient) -> None:
    result = await clock.maintenance.restore("backup.zip", confirm=True)
    assert_type(result, RestoreResult)
    assert_type(result.applied.skipped, int | None)
    assert_type(await clock.maintenance.restore(b"PK", confirm=True), RestoreResult)


def read_why_a_backup_was_rejected(clock: AwtrixClient) -> None:
    try:
        clock.maintenance.restore("backup.zip", confirm=True)
    except RestoreRejectedError as error:
        assert_type(error.result, RestoreResult)
        assert_type(error.status, int)
        assert_type(error.message, str | None)
    except BadRequestError:
        pass


def restore_a_backup_with_a_positional_confirmation(clock: AwtrixClient) -> None:
    clock.maintenance.restore("backup.zip", True)  # type: ignore[call-arg]


def restore_a_backup_with_a_number(clock: AwtrixClient) -> None:
    clock.maintenance.restore("backup.zip", confirm=1)  # type: ignore[arg-type]


def restore_a_backup_that_is_no_path_or_bytes(clock: AwtrixClient) -> None:
    clock.maintenance.restore(5, confirm=True)  # type: ignore[arg-type]
    clock.maintenance.restore(None, confirm=True)  # type: ignore[arg-type]


def install_a_firmware(clock: AwtrixClient) -> None:
    result = clock.maintenance.update_firmware("firmware-awtrix-ng.bin", confirm=True)
    assert_type(result, FirmwareUpdateResult)
    assert_type(result.previous_version, str)
    assert_type(result.version, str)
    assert_type(
        clock.maintenance.update_firmware(
            Path("fw.bin"),
            filename="firmware-awtrix-ng.bin",
            confirm=True,
            timeout=120.0,
            interval=0.5,
        ),
        FirmwareUpdateResult,
    )
    assert_type(
        clock.maintenance.update_firmware(b"x", confirm=True), FirmwareUpdateResult
    )
    assert_type(
        clock.maintenance.update_firmware(bytearray(b"x"), confirm=True),
        FirmwareUpdateResult,
    )
    assert_type(
        clock.maintenance.update_firmware(memoryview(b"x"), timeout=60),
        FirmwareUpdateResult,
    )


async def install_a_firmware_on_the_async_clock(clock: AsyncAwtrixClient) -> None:
    result = await clock.maintenance.update_firmware(b"x", confirm=True)
    assert_type(result, FirmwareUpdateResult)


def read_why_a_firmware_was_not_installed(clock: AwtrixClient) -> None:
    try:
        clock.maintenance.update_firmware(b"x", confirm=True)
    except FirmwareUpdateError as error:
        assert_type(error.reason, str)
        assert_type(error.previous_version, str)
        assert_type(error.version, str | None)
        assert_type(error.update_error, str | None)


def install_a_firmware_with_a_positional_confirmation(clock: AwtrixClient) -> None:
    clock.maintenance.update_firmware(b"x", None, True)  # type: ignore[call-arg]


def install_a_firmware_with_a_number(clock: AwtrixClient) -> None:
    clock.maintenance.update_firmware(b"x", confirm=1)  # type: ignore[arg-type]


def install_a_firmware_that_is_no_path_or_bytes(clock: AwtrixClient) -> None:
    clock.maintenance.update_firmware(5, confirm=True)  # type: ignore[arg-type]
    clock.maintenance.update_firmware(None, confirm=True)  # type: ignore[arg-type]


def restart_the_clock(clock: AwtrixClient) -> None:
    assert_type(clock.device.reboot(), None)


async def restart_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.device.reboot(), None)


def restart_the_clock_with_an_argument(clock: AwtrixClient) -> None:
    clock.device.reboot(True)  # type: ignore[call-arg]


def put_the_clock_to_sleep(clock: AwtrixClient) -> None:
    assert_type(clock.device.sleep(1000), None)
    assert_type(clock.device.sleep(timedelta(minutes=5)), None)
    assert_type(clock.device.sleep(duration=timedelta(seconds=30)), None)


async def put_the_async_clock_to_sleep(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.device.sleep(1000), None)
    assert_type(await clock.device.sleep(timedelta(minutes=5)), None)


def put_the_clock_to_sleep_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.device.sleep(1.5)  # type: ignore[arg-type]
    clock.device.sleep("1000")  # type: ignore[arg-type]
    clock.device.sleep()  # type: ignore[call-arg]


def read_the_log(clock: AwtrixClient) -> list[str]:
    page = clock.device.logs()
    assert_type(page, LogPage)
    assert_type(page.next, int)
    assert_type(page.lines, list[str])
    assert_type(page.first, int | None)
    assert_type(clock.device.logs(after=page.next), LogPage)
    return page.lines


async def read_the_log_of_the_async_clock(clock: AsyncAwtrixClient) -> list[str]:
    page = await clock.device.logs(40)
    assert_type(page, LogPage)
    return page.lines


def read_the_log_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.device.logs("1")  # type: ignore[arg-type]
    clock.device.logs(after=1.5)  # type: ignore[arg-type]
    clock.device.logs(1, 2)  # type: ignore[call-arg]


def read_the_gamepads(clock: AwtrixClient) -> GamepadState:
    state = clock.gamepad.state()
    assert_type(state, GamepadState)
    assert_type(state.devices, list[GamepadDevice])
    assert_type(state.remotes, list[GamepadRemote])
    device = state.devices[0]
    assert_type(device.id, int)
    assert_type(device.state, str)
    assert_type(device.name, str)
    assert_type(device.address, str)
    assert_type(device.player, int | None)
    assert_type(state.remotes[0].session, int)
    assert_type(state.remotes[0].name, str)
    assert_type(state.remotes[0].player, int)
    return state


async def read_the_gamepads_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> GamepadState:
    state = await clock.gamepad.state()
    assert_type(state, GamepadState)
    return state


def start_a_phone(clock: AwtrixClient) -> GamepadRemoteSession:
    assert_type(clock.gamepad.start_remote(), GamepadRemoteSession)
    assert_type(clock.gamepad.start_remote("Phone"), GamepadRemoteSession)
    session = clock.gamepad.start_remote("Phone", 2)
    assert_type(session, GamepadRemoteSession)
    return clock.gamepad.start_remote(name=None, player=1)


async def start_a_phone_with_the_async_clock(
    clock: AsyncAwtrixClient,
) -> GamepadRemoteSession:
    session = await clock.gamepad.start_remote("Phone", 2)
    assert_type(session, GamepadRemoteSession)
    return session


def start_a_phone_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.gamepad.start_remote(5)  # type: ignore[arg-type]
    clock.gamepad.start_remote("Phone", "2")  # type: ignore[arg-type]
    clock.gamepad.start_remote(player=1.0)  # type: ignore[arg-type]
    clock.gamepad.start_remote("Phone", 2, 3)  # type: ignore[call-arg]


def build_the_controls_of_a_virtual_gamepad(session: GamepadRemoteSession) -> bytes:
    controls = GamepadControls(
        buttons=[GamepadButton.A, "start"], dpad=2, lx=0, lt=10, rt=255
    )
    assert_type(controls.mask, int)
    assert_type(controls.pressed, frozenset[GamepadButton])
    assert_type(GamepadControls.released(), GamepadControls)
    assert_type(GamepadControls(buttons=0x801).dpad, int)
    datagram = encode_controls(session.token, 1, controls)
    assert_type(datagram, bytes)
    encode_controls("00112233445566778899aabbccddeeff", 2, controls)
    encode_controls(bytes(16), 3, controls)
    return datagram


def build_the_controls_with_the_wrong_types(session: GamepadRemoteSession) -> None:
    GamepadControls(dpad="2")  # type: ignore[arg-type]
    GamepadControls(buttons=1.5)  # type: ignore[arg-type]
    encode_controls(session.token, "1", GamepadControls())  # type: ignore[arg-type]
    encode_controls(5, 1, GamepadControls())  # type: ignore[arg-type]
    encode_controls(session.token, 1, None)  # type: ignore[arg-type]


def send_the_controls_of_a_virtual_gamepad(session: GamepadRemoteSession) -> int:
    with GamepadSender("clock.invalid", session.port, session.token) as sender:
        assert_type(sender.send(GamepadControls(buttons=["A"])), int)
        assert_type(sender.release(), int)
        sender.close()
    plain = GamepadSender("127.0.0.1", 4214, "00112233445566778899aabbccddeeff")
    try:
        return plain.send(GamepadControls())
    except GamepadSendError:
        return 0
    finally:
        plain.close()


async def send_the_controls_from_async_code(session: GamepadRemoteSession) -> int:
    async with AsyncGamepadSender("clock.invalid", session.port, session.token) as s:
        assert_type(s, AsyncGamepadSender)
        assert_type(await s.send(GamepadControls(dpad=1)), int)
        assert_type(await s.release(), int)
    plain = AsyncGamepadSender("127.0.0.1", 4214, bytes(16))
    assert_type(await plain.open(), AsyncGamepadSender)
    try:
        return await plain.send(GamepadControls())
    except GamepadSendError:
        return 0
    finally:
        await plain.close()


async def send_the_controls_from_async_code_with_wrong_types() -> None:
    AsyncGamepadSender("127.0.0.1", "4214", bytes(16))  # type: ignore[arg-type]
    sender = AsyncGamepadSender("127.0.0.1", 4214, bytes(16))
    sender.send(GamepadControls())  # type: ignore[unused-coroutine]
    await sender.send(None)  # type: ignore[arg-type]


def run_a_phone_session(clock: AwtrixClient) -> int:
    with clock.gamepad.remote("Phone", 2) as phone:
        assert_type(phone, GamepadSession)
        assert_type(phone.info, GamepadRemoteSession)
        assert_type(phone.send(GamepadControls(buttons=["A"])), int)
        return phone.release()


def run_a_phone_session_with_a_port(clock: AwtrixClient) -> None:
    with clock.gamepad.remote(port=14214) as phone:
        phone.release()
    with clock.gamepad.remote(name="x", player=1, port=None):
        pass


async def run_a_phone_session_with_the_async_clock(clock: AsyncAwtrixClient) -> int:
    async with clock.gamepad.remote("Phone", 2, port=14214) as phone:
        assert_type(phone, AsyncGamepadSession)
        assert_type(phone.info, GamepadRemoteSession)
        assert_type(await phone.send(GamepadControls(dpad=1)), int)
        return await phone.release()


def keep_a_phone_session_alive(clock: AwtrixClient) -> None:
    with clock.gamepad.remote("Phone", keepalive=True, interval=0.02) as phone:
        phone.send(GamepadControls())
    sender = GamepadSender("127.0.0.1", 4214, bytes(16), keepalive=True, interval=0.1)
    sender.close()


async def keep_an_async_phone_session_alive(clock: AsyncAwtrixClient) -> None:
    async with clock.gamepad.remote(keepalive=True, interval=0.05) as phone:
        await phone.release()
    async with AsyncGamepadSender(
        "127.0.0.1", 4214, bytes(16), keepalive=True
    ) as sender:
        await sender.release()


def keep_a_phone_session_alive_with_the_wrong_types(clock: AwtrixClient) -> None:
    with clock.gamepad.remote(keepalive="yes"):  # type: ignore[arg-type]
        pass
    with clock.gamepad.remote(interval="1"):  # type: ignore[arg-type]
        pass
    GamepadSender("127.0.0.1", 4214, bytes(16), True)  # type: ignore[call-arg]


def run_a_phone_session_with_the_wrong_types(clock: AwtrixClient) -> None:
    with clock.gamepad.remote(5):  # type: ignore[arg-type]
        pass
    with clock.gamepad.remote("x", 1, 14214):  # type: ignore[call-arg]
        pass
    with clock.gamepad.remote(port="1"):  # type: ignore[arg-type]
        pass


def send_the_controls_with_the_wrong_types() -> None:
    GamepadSender(1, 4214, bytes(16))  # type: ignore[arg-type]
    GamepadSender("127.0.0.1", "4214", bytes(16))  # type: ignore[arg-type]
    GamepadSender("127.0.0.1", 4214, 5)  # type: ignore[arg-type]


def end_a_phone(clock: AwtrixClient, session: GamepadRemoteSession) -> None:
    assert_type(clock.gamepad.stop_remote(session.session), None)


async def end_a_phone_with_the_async_clock(
    clock: AsyncAwtrixClient, session: GamepadRemoteSession
) -> None:
    assert_type(await clock.gamepad.stop_remote(session.session), None)


def end_a_phone_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.gamepad.stop_remote("7")  # type: ignore[arg-type]
    clock.gamepad.stop_remote()  # type: ignore[call-arg]


def read_a_remote_gamepad_session(session: GamepadRemoteSession) -> None:
    assert_type(session.port, int)
    assert_type(session.token, SecretStr)
    assert_type(session.player, int)
    assert_type(session.session, int)
    assert_type(session.token.get_secret_value(), str)


def read_the_gamepads_with_an_argument(clock: AwtrixClient) -> None:
    clock.gamepad.state(1)  # type: ignore[call-arg]


def pair_a_gamepad(clock: AwtrixClient) -> int:
    slot = clock.gamepad.pair()
    assert_type(slot, int)
    return slot


async def pair_a_gamepad_with_the_async_clock(clock: AsyncAwtrixClient) -> int:
    slot = await clock.gamepad.pair()
    assert_type(slot, int)
    return slot


def pair_a_gamepad_with_an_argument(clock: AwtrixClient) -> None:
    clock.gamepad.pair(1)  # type: ignore[call-arg]


def forget_a_gamepad(clock: AwtrixClient) -> None:
    assert_type(clock.gamepad.forget(1), None)
    assert_type(clock.gamepad.forget(slot=2), None)


async def forget_a_gamepad_with_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.gamepad.forget(1), None)


def forget_a_gamepad_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.gamepad.forget("1")  # type: ignore[arg-type]
    clock.gamepad.forget(1.0)  # type: ignore[arg-type]
    clock.gamepad.forget()  # type: ignore[call-arg]


def read_the_mqtt_trust(clock: AwtrixClient) -> MqttTlsState:
    state = clock.mqtt_tls.state()
    assert_type(state, MqttTlsState)
    assert_type(state.ca, str)
    assert_type(state.pending, str | None)
    return state


async def read_the_mqtt_trust_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> MqttTlsState:
    state = await clock.mqtt_tls.state()
    assert_type(state, MqttTlsState)
    return state


def read_the_mqtt_trust_with_an_argument(clock: AwtrixClient) -> None:
    clock.mqtt_tls.state(1)  # type: ignore[call-arg]


def set_the_mqtt_authority(clock: AwtrixClient, pem: str) -> MqttTlsState:
    state = clock.mqtt_tls.set_ca(pem)
    assert_type(state, MqttTlsState)
    assert_type(clock.mqtt_tls.set_ca(pem=pem), MqttTlsState)
    return state


async def set_the_mqtt_authority_with_the_async_clock(
    clock: AsyncAwtrixClient, pem: str
) -> MqttTlsState:
    state = await clock.mqtt_tls.set_ca(pem)
    assert_type(state, MqttTlsState)
    return state


def set_the_mqtt_authority_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.mqtt_tls.set_ca(b"x")  # type: ignore[arg-type]
    clock.mqtt_tls.set_ca(None)  # type: ignore[arg-type]
    clock.mqtt_tls.set_ca()  # type: ignore[call-arg]


def delete_the_mqtt_authority(clock: AwtrixClient) -> MqttTlsState:
    state = clock.mqtt_tls.delete_ca()
    assert_type(state, MqttTlsState)
    return state


async def delete_the_mqtt_authority_with_the_async_clock(
    clock: AsyncAwtrixClient,
) -> MqttTlsState:
    state = await clock.mqtt_tls.delete_ca()
    assert_type(state, MqttTlsState)
    return state


def delete_the_mqtt_authority_with_an_argument(clock: AwtrixClient) -> None:
    clock.mqtt_tls.delete_ca(1)  # type: ignore[call-arg]


def read_the_voice_assistant(clock: AwtrixClient) -> VoiceState:
    state = clock.voice.state()
    assert_type(state, VoiceState)
    assert_type(state.config, VoiceConfig)
    assert_type(state.config.assistant, str)
    assert_type(state.config.wake_cutoff, float | None)
    assert_type(state.config.token_set, bool)
    assert_type(state.state, str)
    assert_type(state.last_error, str)
    assert_type(state.assistant_apps, list[str])
    assert_type(state.pipelines, list[dict[str, Any]])
    return state


async def read_the_voice_assistant_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> VoiceState:
    state = await clock.voice.state()
    assert_type(state, VoiceState)
    return state


def read_the_speech_voice(clock: AwtrixClient) -> SpeechVoice:
    voice = clock.speech.voice()
    assert_type(voice, SpeechVoice)
    assert_type(voice.name, str | None)
    assert_type(voice.max_bytes, int)
    assert_type(voice.size_bytes, int | None)
    assert_type(voice.uploaded, bool | None)
    return voice


async def read_the_speech_voice_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> SpeechVoice:
    voice = await clock.speech.voice()
    assert_type(voice, SpeechVoice)
    return voice


def upload_a_speech_voice(clock: AwtrixClient) -> SpeechVoice:
    clock.speech.upload_voice("voice.atts")
    clock.speech.upload_voice(Path("voice.atts"))
    clock.speech.upload_voice(bytearray(b"pack"))
    voice = clock.speech.upload_voice(b"pack")
    assert_type(voice, SpeechVoice)
    return voice


async def upload_a_speech_voice_with_the_async_clock(
    clock: AsyncAwtrixClient,
) -> SpeechVoice:
    voice = await clock.speech.upload_voice(memoryview(b"pack"))
    assert_type(voice, SpeechVoice)
    return voice


def upload_a_speech_voice_of_another_type(clock: AwtrixClient) -> None:
    clock.speech.upload_voice(5)  # type: ignore[arg-type]
    clock.speech.upload_voice()  # type: ignore[call-arg]


def remove_the_uploaded_speech_voice(clock: AwtrixClient) -> SpeechVoice:
    voice = clock.speech.delete_voice()
    assert_type(voice, SpeechVoice)
    return voice


async def remove_the_uploaded_speech_voice_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> SpeechVoice:
    voice = await clock.speech.delete_voice()
    assert_type(voice, SpeechVoice)
    return voice


def read_a_sign_in(status: OAuthStatus) -> OAuthStatus:
    assert_type(status.name, str)
    assert_type(status.provider, str)
    assert_type(status.scope, str)
    assert_type(status.pkce, bool)
    assert_type(status.client_id, str)
    assert_type(status.client_secret_set, bool)
    assert_type(status.state, str)
    assert_type(status.error, str | None)
    assert_type(status.invalid, str | None)
    return status


def read_the_sign_ins(listed: OAuthList) -> list[OAuthStatus]:
    assert_type(listed.redirect_uri, str)
    assert_type(listed.apps, list[OAuthStatus])
    return listed.apps


def list_the_sign_ins(clock: AwtrixClient) -> OAuthList:
    listed = clock.oauth.list()
    assert_type(listed, OAuthList)
    return listed


async def list_the_sign_ins_of_the_async_clock(clock: AsyncAwtrixClient) -> OAuthList:
    listed = await clock.oauth.list()
    assert_type(listed, OAuthList)
    return listed


def read_one_sign_in(clock: AwtrixClient) -> OAuthStatus:
    status = clock.oauth.get("script")
    assert_type(status, OAuthStatus)
    return status


async def read_one_sign_in_of_the_async_clock(clock: AsyncAwtrixClient) -> OAuthStatus:
    status = await clock.oauth.get("script")
    assert_type(status, OAuthStatus)
    return status


def read_one_sign_in_with_a_number(clock: AwtrixClient) -> None:
    clock.oauth.get(1)  # type: ignore[arg-type]


def save_the_client_of_a_sign_in(clock: AwtrixClient) -> None:
    assert_type(clock.oauth.set_client("script", client_id="id"), None)
    assert_type(
        clock.oauth.set_client("script", client_secret=SecretStr("secret")), None
    )
    assert_type(clock.oauth.set_client("script", clear_secret=True), None)


async def save_the_client_of_a_sign_in_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> None:
    assert_type(await clock.oauth.set_client("script", client_id="id"), None)


def save_the_client_with_a_positional_id(clock: AwtrixClient) -> None:
    clock.oauth.set_client("script", "id")  # type: ignore[call-arg]


def save_the_client_with_a_number(clock: AwtrixClient) -> None:
    clock.oauth.set_client("script", client_id=1)  # type: ignore[arg-type]


def start_a_sign_in(clock: AwtrixClient) -> str:
    address = clock.oauth.start("script")
    assert_type(address, str)
    return address


async def start_a_sign_in_of_the_async_clock(clock: AsyncAwtrixClient) -> str:
    address = await clock.oauth.start("script")
    assert_type(address, str)
    return address


def start_a_sign_in_with_a_number(clock: AwtrixClient) -> None:
    clock.oauth.start(1)  # type: ignore[arg-type]


def finish_a_sign_in(clock: AwtrixClient) -> None:
    assert_type(clock.oauth.finish("script", code="code", state="state"), None)
    assert_type(
        clock.oauth.finish("script", code=SecretStr("code"), state=SecretStr("state")),
        None,
    )


async def finish_a_sign_in_of_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.oauth.finish("script", code="code", state="state"), None)


def finish_a_sign_in_without_the_state(clock: AwtrixClient) -> None:
    clock.oauth.finish("script", code="code")  # type: ignore[call-arg]


def finish_a_sign_in_with_positional_values(clock: AwtrixClient) -> None:
    clock.oauth.finish("script", "code", "state")  # type: ignore[call-arg]


def sign_a_script_out(clock: AwtrixClient) -> None:
    assert_type(clock.oauth.sign_out("script"), None)


async def sign_a_script_out_of_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.oauth.sign_out("script"), None)


def sign_a_script_out_with_a_number(clock: AwtrixClient) -> None:
    clock.oauth.sign_out(1)  # type: ignore[arg-type]


def list_the_sign_ins_with_an_argument(clock: AwtrixClient) -> None:
    clock.oauth.list(1)  # type: ignore[call-arg]


def read_the_keys_of_a_script(status: SecretStatus) -> SecretStatus:
    assert_type(status.keys, list[SecretKeyStatus])
    assert_type(status.invalid, str | None)
    return status


def read_an_api_key(key: SecretKeyStatus) -> SecretKeyStatus:
    assert_type(key.key, str)
    assert_type(key.label, str)
    assert_type(key.help, str)
    assert_type(key.is_set, bool)
    assert_type(key.hosts, list[str])
    return key


def list_the_scripts_with_api_keys(clock: AwtrixClient) -> list[str]:
    names = clock.secrets.list()
    assert_type(names, list[str])
    return names


async def list_the_scripts_with_api_keys_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> list[str]:
    names = await clock.secrets.list()
    assert_type(names, list[str])
    return names


def read_the_keys_of_one_script(clock: AwtrixClient) -> SecretStatus:
    status = clock.secrets.get("script")
    assert_type(status, SecretStatus)
    return status


async def read_the_keys_of_one_script_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> SecretStatus:
    status = await clock.secrets.get("script")
    assert_type(status, SecretStatus)
    return status


def read_the_keys_of_one_script_with_a_number(clock: AwtrixClient) -> None:
    clock.secrets.get(1)  # type: ignore[arg-type]


def save_api_keys(clock: AwtrixClient) -> None:
    assert_type(
        clock.secrets.set("script", {"api_key": "x", "other": SecretStr("y")}), None
    )


async def save_api_keys_of_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.secrets.set("script", {"api_key": "x"}), None)


def save_api_keys_with_a_number(clock: AwtrixClient) -> None:
    clock.secrets.set("script", {"api_key": 1})  # type: ignore[dict-item]


def save_api_keys_with_a_list(clock: AwtrixClient) -> None:
    clock.secrets.set("script", ["api_key"])  # type: ignore[arg-type]


def erase_an_api_key(clock: AwtrixClient) -> None:
    assert_type(clock.secrets.delete("script", "api_key"), None)


async def erase_an_api_key_of_the_async_clock(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.secrets.delete("script", "api_key"), None)


def erase_an_api_key_with_a_number(clock: AwtrixClient) -> None:
    clock.secrets.delete("script", 1)  # type: ignore[arg-type]


def list_the_scripts_with_api_keys_with_an_argument(clock: AwtrixClient) -> None:
    clock.secrets.list(1)  # type: ignore[call-arg]


def read_the_activation(clock: AwtrixClient) -> Activation:
    activation = clock.activation.get()
    assert_type(activation, Activation)
    assert_type(activation.consent, bool | None)
    return activation


async def read_the_activation_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> Activation:
    activation = await clock.activation.get()
    assert_type(activation, Activation)
    return activation


def answer_the_activation_question(clock: AwtrixClient) -> Activation:
    activation = clock.activation.set(False)
    assert_type(activation, Activation)
    return activation


async def answer_the_activation_question_of_the_async_clock(
    clock: AsyncAwtrixClient,
) -> Activation:
    activation = await clock.activation.set(False)
    assert_type(activation, Activation)
    return activation


def answer_the_activation_question_with_a_number(clock: AwtrixClient) -> None:
    clock.activation.set(1)  # type: ignore[arg-type]


def read_the_activation_with_an_argument(clock: AwtrixClient) -> None:
    clock.activation.get(1)  # type: ignore[call-arg]


def read_the_speech_voice_with_an_argument(clock: AwtrixClient) -> None:
    clock.speech.voice(1)  # type: ignore[call-arg]


def read_the_voice_assistant_with_an_argument(clock: AwtrixClient) -> None:
    clock.voice.state(1)  # type: ignore[call-arg]


def change_the_voice_assistant(clock: AwtrixClient) -> None:
    update = VoiceUpdate(assistant="ha", wake_sensitivity="high", wake_cutoff=None)
    assert_type(update.wake_cutoff, float | None)
    assert_type(clock.voice.update(update), None)
    assert_type(clock.voice.update(update=VoiceUpdate(token="abc")), None)


async def change_the_voice_assistant_with_the_async_clock(
    clock: AsyncAwtrixClient,
) -> None:
    assert_type(await clock.voice.update(VoiceUpdate(clear_token=True)), None)


def change_the_voice_assistant_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.voice.update({"wake_word": True})  # type: ignore[arg-type]
    clock.voice.update()  # type: ignore[call-arg]
    VoiceUpdate(wake_sensitivity="loud")  # type: ignore[arg-type]


def start_the_voice_assistant(clock: AwtrixClient) -> None:
    assert_type(clock.voice.start(), None)


async def start_the_voice_assistant_with_the_async_clock(
    clock: AsyncAwtrixClient,
) -> None:
    assert_type(await clock.voice.start(), None)


def start_the_voice_assistant_with_an_argument(clock: AwtrixClient) -> None:
    clock.voice.start(1)  # type: ignore[call-arg]


def follow_the_log(clock: AwtrixClient) -> list[str]:
    seen: list[str] = []
    lines = clock.device.follow_logs(
        interval=0.5, reconnect_timeout=None, history=False
    )
    assert_type(lines, Generator[str, None, None])
    with closing(lines):
        for line in lines:
            assert_type(line, str)
            seen.append(line)
            if len(seen) == 3:
                break
    assert_type(clock.device.follow_logs(), Generator[str, None, None])
    assert_type(
        clock.device.follow_logs(2.0, reconnect_timeout=30), Generator[str, None, None]
    )
    return seen


async def follow_the_log_of_the_async_clock(clock: AsyncAwtrixClient) -> list[str]:
    seen: list[str] = []
    lines = clock.device.follow_logs(interval=0.5)
    assert_type(lines, AsyncGenerator[str, None])
    async with aclosing(lines):
        async for line in lines:
            assert_type(line, str)
            seen.append(line)
            if len(seen) == 3:
                break
    return seen


def follow_the_log_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.device.follow_logs("1")  # type: ignore[arg-type]
    clock.device.follow_logs(reconnect_timeout="1")  # type: ignore[arg-type]
    clock.device.follow_logs(history=1)  # type: ignore[arg-type]
    clock.device.follow_logs(1.0, 10.0)  # type: ignore[call-arg]


def change_the_settings_that_were_read(clock: AwtrixClient) -> Settings:
    settings = clock.settings.get()
    update = settings.to_update()
    assert_type(update, SettingsUpdate)
    update.auto_transition = not bool(settings.auto_transition)
    return clock.settings.update(update)


def list_apps(clock: AwtrixClient) -> list[str]:
    apps = clock.apps.list()
    assert_type(apps, list[AppInfo])
    first = apps[0]
    assert_type(first, AppInfo)
    assert_type(first.name, str)
    return [app.name for app in apps if app.present]


async def list_apps_of_async_clock(clock: AsyncAwtrixClient) -> list[str]:
    apps = await clock.apps.list()
    assert_type(apps, list[AppInfo])
    first = apps[0]
    assert_type(first, AppInfo)
    assert_type(first.name, str)
    return [app.name for app in apps if app.present]


def colors_as_arguments() -> list[Notification]:
    rgb_list: list[int] = [255, 0, 0]
    rgb_tuple = (255, 0, 0)
    hsv_list: list[int | str] = ["HSV", 0, 100, 100]
    return [
        Notification(text_color="#FF0000"),
        Notification(text_color="FF0000"),
        Notification(text_color="#F00"),
        Notification(text_color="F00"),
        Notification(text_color=0xFF0000),
        Notification(text_color=Color(255, 0, 0)),
        Notification(text_color=[255, 0, 0]),
        Notification(text_color=(255, 0, 0)),
        Notification(text_color=rgb_list),
        Notification(text_color=rgb_tuple),
        Notification(text_color=Hsv(0, 100, 100)),
        Notification(text_color=["HSV", 0, 100, 100]),
        Notification(text_color=hsv_list),
        Notification(text_color="palette"),
    ]


def colors_in_a_list() -> Notification:
    return Notification(
        palette=[
            "#FF0000",
            0xFF0000,
            Color(255, 0, 0),
            Hsv(0, 100, 100),
            [255, 0, 0],
            (255, 0, 0),
            ["HSV", 0, 100, 100],
        ]
    )


def colors_by_assignment() -> Notification:
    notification = Notification()
    notification.text_color = "#FF0000"
    notification.text_color = 0xFF0000
    notification.text_color = Color(255, 0, 0)
    notification.text_color = Hsv(0, 100, 100)
    notification.text_color = (255, 0, 0)
    notification.text_color = ["HSV", 0, 100, 100]
    notification.text_color = [255, 0, 0]
    return notification


def durations() -> list[Notification]:
    assigned = Notification()
    assigned.duration_ms = timedelta(seconds=10)
    return [
        Notification(duration_ms=10_000),
        Notification(duration_ms=timedelta(seconds=10)),
        assigned,
    ]


def logins() -> list[Login]:
    assigned = Login()
    assigned.password = "secret"
    return [
        Login(password="secret"),
        Login(password=SecretStr("secret")),
        assigned,
    ]


def read_color(state: State) -> str:
    return state.text_color.to_hex()


def reuse_color(state: State) -> Notification:
    return Notification(text_color=state.text_color)


def reuse_color_list(state: State) -> Notification:
    notification = Notification()
    if state.palette_colors is not None:
        # The new list is needed, as a list[Color] is no list[ColorValue].
        notification.palette = [*state.palette_colors]
    return notification


def names(app: str) -> Selection:
    return Selection(app=app, melody="doorbell", mp3="chime")


def checked_app_name(name: str) -> AppName:
    return TypeAdapter(AppName).validate_python(name)


def read_screen(clock: AwtrixClient) -> tuple[Color, list[list[Color]], bytes]:
    screen = clock.display.screen()
    assert_type(screen, Screen)
    assert_type(screen.width, int)
    assert_type(screen.pixels, list[int])
    corner = screen.pixel(0, 0)
    assert_type(corner, Color)
    rows = screen.rows()
    assert_type(rows, list[list[Color]])
    picture = screen.to_png(scale=8)
    assert_type(picture, bytes)
    return corner, rows, picture


async def read_screen_of_async_clock(
    clock: AsyncAwtrixClient,
) -> tuple[Color, list[list[Color]], bytes]:
    screen = await clock.display.screen()
    assert_type(screen, Screen)
    assert_type(screen.width, int)
    assert_type(screen.pixels, list[int])
    corner = screen.pixel(0, 0)
    assert_type(corner, Color)
    rows = screen.rows()
    assert_type(rows, list[list[Color]])
    picture = screen.to_png(scale=8)
    assert_type(picture, bytes)
    return corner, rows, picture


def payload_texts() -> list[Payload]:
    fragments = [TextFragment(text="Temp ", color="#888888"), TextFragment(text="19")]
    sequence: Sequence[TextFragment] = fragments
    return [
        Payload(text="Door"),
        Payload(text=fragments),
        Payload(text=tuple(fragments)),
        Payload(text=sequence),
        Payload(text=[TextFragment(text="a", color=(1, 2, 3)), TextFragment(text="b")]),
        Payload(text=[]),
    ]


def payload_words() -> list[Payload]:
    case: TextCase = "upper"
    align: TextAlign = "end"
    mode: ScrollMode = "bounce"
    return [
        Payload(text_case="asTyped", text_align="start", scroll="loop"),
        Payload(text_case=case, text_align=align, scroll=mode),
    ]


def payload_numbers() -> list[Payload]:
    assigned = Payload()
    assigned.text_blink_ms = timedelta(milliseconds=400)
    assigned.text_offset_x = -2
    assigned.text_in_front = True
    return [
        Payload(text_blink_ms=600),
        Payload(text_fade_ms=timedelta(seconds=1)),
        Payload(text_offset_x=3, text_in_front=False, font="large"),
        assigned,
    ]


def payload_timing() -> list[Payload]:
    whole: int = 3
    assigned = Payload()
    assigned.duration_ms = timedelta(seconds=2)
    assigned.repeat = 1
    return [
        Payload(duration_ms=5000, repeat=2),
        Payload(duration_ms=timedelta(seconds=10), repeat=whole),
        assigned,
    ]


def payload_color(color: ColorValue) -> Payload:
    return Payload(text="Door", text_color=color)


def payload_colors() -> list[Payload]:
    return [
        payload_color("#ff8800"),
        payload_color(Hsv(10, 100, 100)),
        payload_color(Color(1, 2, 3)),
        Payload(text_color="palette"),
    ]


def payload_scrolls() -> list[Payload]:
    direction: ScrollDirection = "right"
    entry: ScrollEntry = "offscreen"
    when_fits: ScrollWhenFits = "scroll"
    assigned = Payload()
    assigned.scroll = Scroll(speed=60)
    return [
        Payload(
            scroll=Scroll(
                mode="loop",
                direction=direction,
                entry=entry,
                when_fits=when_fits,
                speed=50,
                gap=4,
                hold_ms=timedelta(0),
            )
        ),
        Payload(scroll=Scroll(hold_ms=1500)),
        assigned,
    ]


def payload_icons() -> list[Payload]:
    mode: IconMode = "pushOnce"
    placed: Sequence[PlacedIcon] = (PlacedIcon(icon="door"),)
    assigned = Payload()
    assigned.icon = "1234"
    assigned.icon_mode = "fixed"
    assigned.icon_offset_x = 2
    assigned.icon_gap = 1
    assigned.icons = [PlacedIcon(icon="lamp", x=3)]
    return [
        Payload(icon="1234", icon_mode="push", icon_offset_x=-2, icon_gap=0),
        Payload(icon="1234", icon_mode=mode),
        Payload(
            icons=[PlacedIcon(icon="lamp", x=0, y=0), PlacedIcon(icon="lamp", x=16)]
        ),
        Payload(icons=(PlacedIcon(icon="lamp", y=2),)),
        Payload(icons=placed),
        Payload(icons=[]),
        assigned,
    ]


def payload_layout() -> list[Payload]:
    box = LayoutBox(x=0, y=0, width=26, height=16)
    regions: Sequence[LayoutRegion] = (
        LayoutRegion(id="title", box=box, text="Hi", color="palette", palette="Ocean"),
        LayoutRegion(
            id="chart",
            box=LayoutBox(x=26, y=0, width=26, height=16),
            chart=LayoutChart(values=[1, 2, 3], type="bar", min=0, max=5),
        ),
    )
    layout = Layout(regions=regions, effect="Plasma", effect_speed=2)
    assert_type(layout.regions, Sequence[LayoutRegion])
    assert_type(layout.version, Literal[1])
    assigned = Payload()
    assigned.layout = layout
    return [Payload(layout=layout, duration_ms=3000, repeat=2), assigned]


def layout_region_periods() -> list[LayoutRegion]:
    box = LayoutBox(x=0, y=0, width=32, height=8)
    assigned = LayoutRegion(id="fade", box=box, text="Hi")
    assigned.text_fade_ms = timedelta(seconds=1)
    return [
        LayoutRegion(
            id="blink", box=box, text="Hi", text_blink_ms=timedelta(milliseconds=400)
        ),
        assigned,
    ]


def payload_data_url(path: Path, data: bytes) -> list[Payload]:
    from_file = icon_data_url(path)
    assert_type(from_file, str)
    return [
        Payload(icon=from_file),
        Payload(icon=icon_data_url(data)),
        Payload(icons=[PlacedIcon(icon=icon_data_url(data), x=1)]),
    ]


def payload_icons_forwarded(
    icon: str | None = None,
    icon_mode: IconMode | None = None,
    icons: Sequence[PlacedIcon] | None = None,
) -> Payload:
    given: dict[str, Any] = {"icon": icon, "icon_mode": icon_mode, "icons": icons}
    return Payload(
        **{name: value for name, value in given.items() if value is not None}
    )


def payload_charts() -> list[Payload]:
    values: Sequence[int] = (1, 2, 3)
    color: ColorValue | Literal["palette"] = "palette"
    assigned = Payload()
    assigned.bar_chart = [1, -2]
    assigned.line_chart = (3, 4)
    assigned.chart_autoscale = False
    assigned.chart_color = "#fff"
    return [
        Payload(bar_chart=[1, 2, 3], chart_autoscale=True),
        Payload(line_chart=values, chart_color=color),
        Payload(bar_chart=(), chart_color=Color(1, 2, 3)),
        Payload(chart_color="palette"),
        assigned,
    ]


def payload_progress() -> list[Payload]:
    color: ColorValue | Literal["palette"] = "palette"
    track: ColorValue = "#102030"
    level: int = 40
    assigned = Payload()
    assigned.progress = 100
    assigned.progress_color = Hsv(10, 20, 30)
    assigned.progress_track_color = (1, 2, 3)
    return [
        Payload(progress=level, progress_color=color, progress_track_color=track),
        Payload(progress=-1),
        Payload(progress_color="palette", progress_track_color=Color(1, 2, 3)),
        assigned,
    ]


def payload_effects() -> list[Payload]:
    speed: float = 2.5
    whole: int = 2
    name: str = "Plasma"
    assigned = Payload()
    assigned.effect = "Fade"
    assigned.effect_speed = 0.1
    assigned.overlay = "rain"
    background = Payload()
    background.background_color = "#000"
    return [
        Payload(effect=name, effect_speed=speed),
        Payload(effect_speed=whole, overlay=""),
        Payload(background_color=Color(1, 2, 3), overlay=name.lower()),
        assigned,
        background,
    ]


def payload_palettes() -> list[Payload]:
    stops: list[PaletteStop] = [PaletteStop(color="#102030", pos=0)]
    colors: list[Color] = [Color(1, 2, 3), Color(4, 5, 6)]
    texts: Sequence[ColorValue] = ["#102030", 0x405060]
    speed: float = 1.5
    assigned = Payload()
    assigned.palette = stops
    assigned.palette_blend = False
    assigned.palette_span = 12
    assigned.palette_speed = 3
    return [
        Payload(palette="Ocean", palette_blend=True),
        Payload(palette=stops, palette_span=0, palette_speed=speed),
        Payload(palette=colors),
        Payload(palette=texts),
        Payload(palette=(Hsv(1, 2, 3), (4, 5, 6))),
        Payload(palette=None),
        assigned,
    ]


def payload_palette_mixed() -> Payload:
    # Colors and stops in one list type-check, as the type of the field is
    # str | Sequence[ColorValue | PaletteStop]. Validating refuses the list.
    mixed: list[ColorValue | PaletteStop] = [
        "#102030",
        PaletteStop(color="#405060", pos=50),
    ]
    return Payload(palette=mixed)


def payload_palette_dict_stop() -> Payload:
    # A dict is not a stop, which mypy refuses and validating does too.
    return Payload(palette=[{"color": "#102030", "pos": 0}])  # type: ignore[list-item]


def payload_drawings() -> list[Payload]:
    rects: list[DrawRect] = [DrawRect(x=0, y=0, w=2, h=2)]
    mixed = [DrawPixel(x=1, y=2), DrawLine(x1=0, y1=0, x2=3, y2=3, color="#f00")]
    commands: Sequence[DrawCommand] = [
        DrawCircle(cx=4, cy=4, r=2),
        DrawText(x=0, y=1, text="Hi"),
    ]
    chain = Drawing().rect_fill(0, 0, 8, 8, "#102030").text(1, 1, "Hi")
    assigned = Payload()
    assigned.draw = Drawing().pixel(0, 0)
    assigned.draw = (DrawPixels(color=None, points=[(1, 2), [3, 4]]),)
    return [
        Payload(draw=chain),
        Payload(draw=chain.circle(4, 4, 2, Color(1, 2, 3)).pixel(1, 1)),
        Payload(draw=rects),
        Payload(draw=mixed),
        Payload(draw=commands),
        Payload(draw=[DrawPixel(x=1, y=2), DrawRect(x=0, y=0, w=1, h=1)]),
        Payload(draw=(DrawPixel(x=1, y=2), DrawText(x=0, y=0, text="A"))),
        Payload(draw=[]),
        Payload(draw=Drawing()),
        Payload(draw=Drawing(mixed).bitmap(0, 0, 1, 1, b"\x01\x02\x03")),
        Payload(draw=Drawing().bitmap(0, 0, 2, 1, ["#f00", (0, 255, 0)])),
        assigned,
    ]


def payload_draw_forwarded(draw: DrawValue | None = None) -> Payload:
    given: dict[str, Any] = {"draw": draw}
    return Payload(
        **{name: value for name, value in given.items() if value is not None}
    )


def payload_draw_of_strings() -> Payload:
    # Strings are not commands, which mypy refuses and validating does too.
    names: list[str] = ["pixel"]
    return Payload(draw=names)  # type: ignore[arg-type]


def payload_draw_of_a_dict_command() -> Payload:
    # A dict is not a command, and nor is a list of values.
    return Payload(draw=[{"x": 1, "y": 2}])  # type: ignore[list-item]


def payload_visuals_forwarded(
    bar_chart: Sequence[int] | None = None,
    chart_color: ColorValue | Literal["palette"] | None = None,
    progress: int | None = None,
    progress_track_color: ColorValue | None = None,
    effect: str | None = None,
    effect_speed: float | None = None,
    palette: PaletteValue | None = None,
    palette_speed: float | None = None,
) -> Payload:
    given: dict[str, Any] = {
        "bar_chart": bar_chart,
        "chart_color": chart_color,
        "progress": progress,
        "progress_track_color": progress_track_color,
        "effect": effect,
        "effect_speed": effect_speed,
        "palette": palette,
        "palette_speed": palette_speed,
    }
    return Payload(
        **{name: value for name, value in given.items() if value is not None}
    )


def payload_forwarded(
    text: str | Sequence[TextFragment] | None = None,
    text_color: ColorValue | Literal["palette"] | None = None,
    scroll: ScrollMode | Scroll | None = None,
    blink: int | timedelta | None = None,
) -> Payload:
    given: dict[str, Any] = {
        "text": text,
        "text_color": text_color,
        "scroll": scroll,
        "text_blink_ms": blink,
    }
    return Payload(
        **{name: value for name, value in given.items() if value is not None}
    )


def notification_sounds() -> list[Notification]:
    names: list[str] = ["ding", "dong"]
    mixed: list[str | Sound] = ["ding", Sound.rtttl("a:d=4,o=5,b=100:c", loop=True)]
    sounds: list[Sound] = [Sound.file("ding"), Sound.track(3)]
    sequence: Sequence[str] = ("ding", "dong")
    assigned = Notification()
    assigned.sound = Sound.speech("Hello")
    assigned.sound = (Sound.song("x"), "ding")
    cleared = Notification(sound="ding")
    cleared.sound = None
    return [
        Notification(sound="ding"),
        Notification(sound=""),
        Notification(sound=None),
        Notification(sound=Sound.file("ding", loop=True)),
        Notification(sound=Sound.rtttl("a:d=4,o=5,b=100:c")),
        Notification(sound=Sound.song("x")),
        Notification(sound=Sound.speech("Hello", loop=False)),
        Notification(sound=Sound.track(3)),
        Notification(sound=Sound(kind="file", value="ding", loop=True)),
        Notification(sound=names),
        Notification(sound=mixed),
        Notification(sound=sounds),
        Notification(sound=sequence),
        Notification(sound=(Sound.file("a"), "b")),
        assigned,
        cleared,
    ]


def notification_sound_of_a_station() -> Notification:
    return Notification(sound=Sound.station("jazz"))


def notification_sound_of_a_station_by_position() -> Notification:
    return Notification(sound=Sound.station(0))


def notification_sound_of_a_station_in_a_list() -> Notification:
    return Notification(sound=["ding", Sound.station("jazz")])


def notification_sound_forwarded(sound: SoundInput | None = None) -> Notification:
    given: dict[str, Any] = {"sound": sound}
    return Notification(**{k: v for k, v in given.items() if v is not None})


def notification_sound_of_a_number() -> Notification:
    return Notification(sound=5)  # type: ignore[arg-type]


def notification_sound_of_a_dict() -> Notification:
    return Notification(sound={"file": "ding"})  # type: ignore[arg-type]


def notification_sound_of_a_list_of_numbers() -> Notification:
    return Notification(sound=[1, 2])  # type: ignore[list-item]


def notification_sound_without_a_value() -> Notification:
    return Notification(sound=Sound(kind="file"))  # type: ignore[call-arg]


def sound_of_a_station_with_loop() -> Sound:
    return Sound.station("jazz", loop=True)  # type: ignore[call-arg]


def read_the_system(clock: AwtrixClient) -> SystemConfig:
    return clock.system.get()


def read_the_hostname(clock: AwtrixClient) -> str | None:
    config = clock.system.get()
    assert_type(config.hostname, str | None)
    assert_type(config.mqtt_port, int | None)
    assert_type(config.mqtt_enabled, bool | None)
    assert_type(config.temp_offset, float | None)
    return config.hostname


def read_the_secrets(clock: AwtrixClient) -> str | None:
    config = clock.system.get(include_secrets=True)
    assert_type(config.wifi_pass, SecretStr | None)
    assert_type(config.script_host_key, SecretStr | None)
    return None if config.wifi_pass is None else config.wifi_pass.get_secret_value()


def read_the_system_without_the_secrets(clock: AwtrixClient) -> SystemConfig:
    return clock.system.get(include_secrets=False)


def a_secret_is_no_str(clock: AwtrixClient) -> str | None:
    return clock.system.get(include_secrets=True).wifi_pass  # type: ignore[return-value]


def a_secret_is_no_str_to_assign(clock: AwtrixClient) -> None:
    host: str | None = clock.system.get(include_secrets=True).mqtt_pass  # type: ignore[assignment]
    print(host)


def read_the_secrets_by_position(clock: AwtrixClient) -> SystemConfig:
    return clock.system.get(True)  # type: ignore[call-arg]


async def read_the_system_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> SecretStr | None:
    plain = await clock.system.get()
    assert_type(plain, SystemConfig)
    config = await clock.system.get(include_secrets=True)
    return config.auth_pass


async def read_the_secrets_by_position_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> SystemConfig:
    return await clock.system.get(True)  # type: ignore[call-arg]


def update_the_system(clock: AwtrixClient) -> SystemConfig:
    config = clock.system.update(SystemUpdate(hostname="clock", mqtt_port=1883))
    assert_type(config, SystemConfig)
    assert_type(config.hostname, str | None)
    return config


def update_the_secrets_of_the_system(clock: AwtrixClient) -> SystemConfig:
    return clock.system.update(SystemUpdate(wifi_pass="text", auth_pass=SecretStr("x")))


async def update_the_system_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> SystemConfig:
    config = await clock.system.update(SystemUpdate(web_port=80))
    assert_type(config, SystemConfig)
    return config


def update_the_system_with_a_dict(clock: AwtrixClient) -> SystemConfig:
    return clock.system.update({"hostname": "clock"})  # type: ignore[arg-type]


def update_the_system_with_a_config(clock: AwtrixClient) -> SystemConfig:
    return clock.system.update(SystemConfig())  # type: ignore[arg-type]


def update_the_system_by_keyword(clock: AwtrixClient) -> SystemConfig:
    return clock.system.update(hostname="clock")  # type: ignore[call-arg]


def a_system_update_with_a_str_for_a_number() -> SystemUpdate:
    return SystemUpdate(mqtt_port="1883")  # type: ignore[arg-type]


def a_system_update_with_a_number_for_a_text() -> SystemUpdate:
    return SystemUpdate(hostname=5)  # type: ignore[arg-type]


def a_system_update_with_a_wrong_panel_word() -> SystemUpdate:
    return SystemUpdate(panel_start="middle")  # type: ignore[arg-type]


def a_system_update_with_an_unknown_field() -> SystemUpdate:
    return SystemUpdate(wifiPas="x")  # type: ignore[call-arg]


def set_up_a_new_clock(clock: AwtrixClient) -> None:
    assert_type(clock.system.configure_wifi("net-a", "text"), None)
    clock.system.configure_wifi("net-a", SecretStr("text"), hostname="kitchen")
    clock.system.configure_wifi("net-a", None, reboot=False)


async def set_up_a_new_clock_with_the_async_client(clock: AsyncAwtrixClient) -> None:
    assert_type(await clock.system.configure_wifi("net-a", "text"), None)
    await clock.system.configure_wifi("net-a", None, hostname="kitchen", reboot=False)


def set_up_a_new_clock_without_a_password(clock: AwtrixClient) -> None:
    clock.system.configure_wifi("net-a")  # type: ignore[call-arg]


def set_up_a_new_clock_with_a_hostname_by_position(clock: AwtrixClient) -> None:
    clock.system.configure_wifi("net-a", None, "kitchen")  # type: ignore[call-arg]


def set_up_a_new_clock_with_a_number_as_the_password(clock: AwtrixClient) -> None:
    clock.system.configure_wifi("net-a", 5)  # type: ignore[arg-type]


def set_up_a_new_clock_with_a_text_as_the_reboot(clock: AwtrixClient) -> None:
    clock.system.configure_wifi("net-a", None, reboot="yes")  # type: ignore[arg-type]


def act_for_the_script_host(clock: AwtrixClient) -> None:
    # Only checked by the type checker: it would send the pairing key.
    assert_type(clock.script_host.act("made-up-key", "next"), None)
    clock.script_host.act(SecretStr("made-up-key"), "hold", hold=True)
    clock.script_host.act("made-up-key", "press", app="a", button=1)


async def act_for_the_script_host_with_the_async_client(
    clock: AsyncAwtrixClient,
) -> None:
    assert_type(await clock.script_host.act("made-up-key", "next"), None)
    await clock.script_host.act(SecretStr("made-up-key"), "show", app="a")


def act_for_the_script_host_with_the_wrong_types(clock: AwtrixClient) -> None:
    clock.script_host.act(5, "next")  # type: ignore[arg-type]
    clock.script_host.act("made-up-key", 5)  # type: ignore[arg-type]
    clock.script_host.act()  # type: ignore[call-arg]
    clock.script_host.act(key="made-up-key", act="next")  # type: ignore[call-arg]


def find_clocks() -> list[str]:
    # Only checked by the type checker: it would send a broadcast.
    found = discover()
    assert_type(found, list[DiscoveredClock])
    assert_type(found[0].hostname, str)
    assert_type(found[0].address, str)
    assert_type(found[0].port, int)
    subnet = discover(0.5, "192.0.2.255", request_port=4210, reply_port=4211)
    assert_type(subnet, list[DiscoveredClock])
    return [clock.hostname for clock in found]


async def find_clocks_without_blocking() -> list[DiscoveredClock]:
    found = await discover_async(1, broadcast="192.0.2.255")
    assert_type(found, list[DiscoveredClock])
    return found


def find_clocks_by_mdns() -> list[str]:
    # Only checked by the type checker: it would send a multicast query.
    found = discover_mdns()
    assert_type(found, list[DiscoveredClock])
    assert_type(found[0].id, str | None)
    assert_type(discover_mdns(0.5), list[DiscoveredClock])
    return [clock.hostname for clock in found]


async def find_clocks_by_mdns_without_blocking() -> list[DiscoveredClock]:
    found = await discover_mdns_async(timeout=1)
    assert_type(found, list[DiscoveredClock])
    return found


def find_clocks_by_mdns_with_the_wrong_types() -> None:
    discover_mdns("2")  # type: ignore[arg-type]
    discover_mdns(2.0, "192.0.2.255")  # type: ignore[call-arg]
    discover_mdns(interfaces=["192.0.2.1"])  # type: ignore[call-arg]


def find_clocks_and_handle_the_error() -> None:
    try:
        discover()
    except DiscoveryError as error:
        assert_type(error, DiscoveryError)


def find_clocks_with_the_wrong_types() -> None:
    discover("2")  # type: ignore[arg-type]
    discover(2.0, 5)  # type: ignore[arg-type]
    discover(2.0, "192.0.2.255", 4210)  # type: ignore[call-arg]
    discover(request_port="4210")  # type: ignore[arg-type]


def build_a_clock_by_hand() -> DiscoveredClock:
    clock = DiscoveredClock(hostname="clock.example", address="192.0.2.10")
    assert_type(clock.port, int)
    assert_type(clock.id, str | None)
    return clock


def build_a_clock_with_an_id_by_hand() -> DiscoveredClock:
    return DiscoveredClock(
        hostname="clock.example", address="192.0.2.10", port=8080, id="0123456789ab"
    )
