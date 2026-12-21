"""Tests that keep the readme and the docs in step with the code."""

import ast
import asyncio
import builtins
import dataclasses
import inspect
import math
import re
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import BaseModel, SecretStr, ValidationError

import awtrixng
from awtrixng import (
    ActivationResource,
    AppsResource,
    AsyncGamepadSender,
    AudioMelodiesResource,
    AudioMp3Resource,
    AudioResource,
    AudioStationsResource,
    AwtrixClient,
    Capabilities,
    Color,
    ConfirmationRequiredError,
    DeviceResource,
    DiscoveryError,
    DisplayResource,
    DrawBitmap,
    DrawCommand,
    Drawing,
    DrawPixel,
    DrawPixels,
    FilesResource,
    GamepadControls,
    GamepadResource,
    GamepadSender,
    Hsv,
    IconsResource,
    IndicatorsResource,
    Layout,
    LayoutBox,
    LayoutChart,
    LayoutRegion,
    MaintenanceResource,
    MqttTlsResource,
    Notification,
    NotificationsResource,
    OAuthResource,
    PaletteStop,
    Payload,
    PayloadTooLargeError,
    PushedApp,
    RadioStation,
    ScriptHostResource,
    ScriptSoundsResource,
    Scroll,
    SecretsResource,
    Settings,
    SettingsResource,
    SettingsUpdate,
    Sound,
    SpeechResource,
    TextFragment,
    UnsupportedFeatureError,
    VoiceResource,
    VoiceUpdate,
    WebUiRoutesDisabledError,
    WeekdayBarUpdate,
    encode_controls,
    icon_data_url,
)
from awtrixng._firmware import check_arguments as check_firmware_arguments
from awtrixng._firmware import check_image_size, firmware_name
from awtrixng._following import check_arguments as check_follow_arguments
from awtrixng._multipart import encode_multipart
from awtrixng._requests.activation import set_activation
from awtrixng._requests.apps import (
    delete_app,
    get_builtin_config,
    push_app,
    push_apps,
    set_app_enabled,
    set_app_order,
    show_app,
    update_builtin_config,
)
from awtrixng._requests.audio import (
    delete_melody,
    delete_mp3,
    play_clip,
    play_sound,
    rename_mp3,
    replace_stations,
    save_melody,
    stop_audio,
    upload_mp3,
)
from awtrixng._requests.base import BodyLimit, Operation, encode_json
from awtrixng._requests.device import sleep_device
from awtrixng._requests.display import update_moodlight, update_overlay
from awtrixng._requests.files import (
    delete_file,
    download_file,
    list_files,
    upload_file,
)
from awtrixng._requests.firmware import update_firmware
from awtrixng._requests.gamepad import (
    forget_gamepad,
    start_remote_gamepad,
    stop_remote_gamepad,
)
from awtrixng._requests.icons import (
    delete_icon_origin,
    rename_icon,
    set_icon_origin,
)
from awtrixng._requests.indicators import clear_indicator, set_indicator
from awtrixng._requests.limits import (
    LARGE_LIMIT,
    check_size,
    payload_too_large,
    takes_body,
)
from awtrixng._requests.logs import get_logs
from awtrixng._requests.maintenance import factory_reset_device, restore_backup
from awtrixng._requests.mqtt_tls import set_mqtt_tls_ca
from awtrixng._requests.notifications import dismiss_notification, send_notification
from awtrixng._requests.oauth import (
    finish_sign_in,
    get_sign_in,
    set_client,
    sign_out,
    start_sign_in,
)
from awtrixng._requests.requirements import is_met, unsupported
from awtrixng._requests.script_host import act_script_host, get_script_host
from awtrixng._requests.scripts import (
    delete_script_sound,
    delete_script_sounds,
    get_script_config,
    get_script_data,
    get_script_source,
    install_script,
    list_script_sounds,
    update_script,
    update_script_config,
    update_script_data,
    upload_script_sound,
)
from awtrixng._requests.secrets import delete_secret, get_secret_keys, set_secrets
from awtrixng._requests.settings import reset_settings, update_settings
from awtrixng._requests.speech import upload_speech_voice
from awtrixng._requests.system import wifi_setup_update
from awtrixng._requests.voice import start_voice, update_voice
from awtrixng._resources.audio import _read_clip, read_source
from awtrixng._resources.files import _read_source as read_file_source
from awtrixng._resources.gamepad import _check_port as _check_remote_port
from awtrixng._resources.maintenance import _read_backup as read_backup
from awtrixng._resources.maintenance import _resolve_image as resolve_image
from awtrixng._transport import check_web_ui, client_config
from awtrixng._waiting import check_arguments
from awtrixng.discovery import (
    discover,
    discover_async,
    discover_mdns,
    discover_mdns_async,
)
from awtrixng.virtual_gamepad import _check_interval, _check_keepalive
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.pems import CA as _CA

_ROOT = Path(__file__).parent.parent
_README = (_ROOT / "README.md").read_text(encoding="utf-8")
_SECTION = "### Inputs that the library refuses"


def _remove(name: str, sounds: object) -> None:
    """Call ``scripts.remove`` on a client that sends nothing, as it refuses first."""
    with AwtrixClient("clock.invalid") as clock:
        clock.scripts.remove(name, sounds=_bad(sounds))


def _bad(value: object) -> Any:
    """Return a value that the type checker takes for any type."""
    return value


def _unix_path(call: Callable[[], object]) -> Callable[[], object]:
    """Return the call of a path with a backslash, which is skipped on Windows."""

    def run() -> object:
        if sys.platform == "win32":
            pytest.skip(
                "a backslash separates folders on Windows, so the file name "
                "holds no backslash"
            )
        return call()

    return run


async def _discover_mdns_in_a_loop() -> object:
    """Call the blocking mDNS discovery from inside a running event loop."""
    return discover_mdns(0.1)


def _discover_mdns_without_zeroconf() -> object:
    """Call the mDNS discovery while the package zeroconf cannot be imported."""
    with patch.dict(sys.modules, {"zeroconf": None, "zeroconf.asyncio": None}):
        return discover_mdns(0.1)


_STATION = RadioStation(name="A", url="http://a.invalid/")
# A name that the model does not take, put in without a check.
_NUMBER_NAME: dict[str, Any] = {"name": 5, "url": "http://a.invalid/"}


def _app() -> PushedApp:
    return PushedApp(text="Hi")


def _configure_wifi(**arguments: Any) -> None:
    """Call ``system.configure_wifi`` on a client that sends nothing."""
    with AwtrixClient("clock.invalid") as clock:
        clock.system.configure_wifi(**arguments)


def _too_large() -> None:
    assert check_size(BodyLimit.PLATFORM, LARGE_LIMIT + 1).name == "ASK_PLATFORM"
    assert not takes_body("tc002", LARGE_LIMIT + 1)
    raise payload_too_large(BodyLimit.PLATFORM, LARGE_LIMIT + 1, "tc002")


def _clip_too_large() -> None:
    operation = play_clip(bytes(LARGE_LIMIT + 1))
    assert check_size(operation.body_limit, LARGE_LIMIT + 1).name == "REFUSE"
    raise payload_too_large(operation.body_limit, LARGE_LIMIT + 1)


def _speech_voice_too_large() -> None:
    operation = upload_speech_voice(bytes(LARGE_LIMIT))
    size = len(encode_multipart(operation.files)[0])
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


def _origin_too_large() -> None:
    operation = set_icon_origin("a.gif", "h" * 1100, "a", "0" * 64)
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


def _voice_too_large() -> None:
    operation = update_voice(VoiceUpdate(token='"' * 4096))
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


def _sign_in_too_large() -> None:
    operation = set_client("script", client_id="a" * 4096, client_secret="b" * 4096)
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}


def _refused_on(capabilities: dict[str, Any], operation: Operation[None]) -> None:
    """Raise what a client raises for an operation on a clock of these capabilities."""
    clock = Capabilities.model_validate(capabilities)
    for requirement in operation.requirements:
        if not is_met(requirement, clock):
            raise unsupported(requirement, clock)


def _client_without_the_option() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=1.0,
        upload_timeout=1.0,
        max_retries=0,
        allow_web_ui_routes=False,
    )


def _voice_without_the_option() -> None:
    check_web_ui(
        _client_without_the_option(), update_voice(VoiceUpdate(wake_word=True))
    )


def _voice_start_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), start_voice())


def _sign_out_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), sign_out("script"))


def _set_client_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), set_client("script", client_id="a"))


def _start_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), start_sign_in("script"))


def _finish_without_the_option() -> None:
    check_web_ui(
        _client_without_the_option(), finish_sign_in("script", code="c", state="s")
    )


def _set_secrets_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), set_secrets("script", {"key": "v"}))


def _secrets_too_large() -> None:
    values = {f"k{index}": "v" * 512 for index in range(40)}
    operation = set_secrets("script", values)
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


def _delete_secret_without_the_option() -> None:
    check_web_ui(_client_without_the_option(), delete_secret("script", "key"))


def _finish_too_large() -> None:
    operation = finish_sign_in("script", code="a" * 4096, state="b" * 4096)
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "REFUSE"
    raise payload_too_large(operation.body_limit, size)


def _nested(levels: int) -> object:
    value: Any = 1
    for _ in range(levels):
        value = {"a": value}
    return value


def _itself() -> object:
    value: list[Any] = []
    value.append(value)
    return value


def _data_too_large() -> None:
    operation = update_script_data("a", {"k": "x" * (LARGE_LIMIT + 1)})
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "ASK_PLATFORM"
    assert not takes_body("tc002", size)
    raise payload_too_large(operation.body_limit, size, "tc002")


def _config_too_large() -> None:
    operation = update_script_config("a", {"k": "x" * (LARGE_LIMIT + 1)})
    size = len(encode_json(operation.json_body))
    assert check_size(operation.body_limit, size).name == "ASK_PLATFORM"
    assert not takes_body("tc002", size)
    raise payload_too_large(operation.body_limit, size, "tc002")


def _too_many_values() -> None:
    # A list of ten copies of a list, thirteen times: 10**13 values to look at.
    value: list[Any] = [1]
    for _ in range(12):
        value = [value] * 10
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("awtrixng._requests.scripts._MAX_DATA_NODES", 1000)
        update_script_data("a", {"k": value})


_BOX = LayoutBox(x=0, y=0, width=4, height=4)


def _region(**content: Any) -> LayoutRegion:
    return LayoutRegion(id="a", box=_BOX, **content)


def _regions(count: int, *, ids: bool = True) -> Layout:
    return Layout(
        regions=[
            LayoutRegion(id=f"r{i}" if ids else "r", box=_BOX, progress=1)
            for i in range(count)
        ]
    )


# A phrase of a row of the table in the readme, a call that the row says is
# refused, and the error that it raises.
_Case = tuple[str, Callable[[], object], type[Exception]]

_CASES: list[_Case] = [
    # Names.
    *(
        ("An app name that is empty, longer than 32", call, ValueError)
        for call in (
            lambda: push_app("", _app()),
            lambda: push_app("a" * 33, _app()),
            lambda: push_app("a.b", _app()),
            lambda: push_app("a b", _app()),
            lambda: push_app("ä", _app()),
            lambda: push_apps("order", [_app()]),
            lambda: delete_app("active"),
            lambda: delete_app("next"),
            lambda: delete_app("previous"),
            lambda: delete_app(_bad(1)),
        )
    ),
    *(
        (
            "An app name for `builtin_config` or `update_builtin_config`",
            call,
            ValueError,
        )
        for call in (
            lambda: get_builtin_config(""),
            lambda: get_builtin_config("a" * 33),
            lambda: get_builtin_config("a b"),
            lambda: get_builtin_config("active"),
            lambda: get_builtin_config("next"),
            lambda: get_builtin_config("previous"),
            lambda: get_builtin_config("order"),
            lambda: get_builtin_config(_bad(1)),
            lambda: update_builtin_config("", {"time24h": False}),
            lambda: update_builtin_config("a/b", {"time24h": False}),
            lambda: update_builtin_config(_bad(None), {"time24h": False}),
        )
    ),
    *(
        ("An app name for `show` that is empty", call, ValueError)
        for call in (
            lambda: show_app(""),
            lambda: show_app("a" * 33),
            lambda: show_app("a b"),
            lambda: show_app("ä"),
            lambda: show_app("active"),
            lambda: show_app("next"),
            lambda: show_app("previous"),
            lambda: show_app("order"),
            lambda: show_app(_bad(1)),
            lambda: show_app(_bad(None)),
        )
    ),
    *(
        ("An app name for `set_enabled` that is empty", call, ValueError)
        for call in (
            lambda: set_app_enabled("", True),
            lambda: set_app_enabled("a" * 33, True),
            lambda: set_app_enabled("a b", True),
            lambda: set_app_enabled("ä", True),
            lambda: set_app_enabled("active", True),
            lambda: set_app_enabled("next", True),
            lambda: set_app_enabled("previous", True),
            lambda: set_app_enabled("order", True),
            lambda: set_app_enabled(_bad(1), True),
            lambda: set_app_enabled(_bad(None), True),
        )
    ),
    *(
        (
            "A name in `disabled` or `order` of `set_order` that is empty",
            call,
            ValueError,
        )
        for call in (
            lambda: set_app_order([""], []),
            lambda: set_app_order(["a" * 33], []),
            lambda: set_app_order(["a b"], []),
            lambda: set_app_order(["ä"], []),
            lambda: set_app_order(["active"], []),
            lambda: set_app_order([], ["next"]),
            lambda: set_app_order([], ["previous"]),
            lambda: set_app_order([], ["order"]),
            lambda: set_app_order([], ["ok", ""]),
        )
    ),
    *(
        ("A notification name that is empty", call, ValueError)
        for call in (
            lambda: Notification(name=""),
            lambda: Notification(name="active"),
            lambda: Notification(name="."),
            lambda: Notification(name=".."),
            lambda: Notification(name="a/b"),
            lambda: Notification(name="a\nb"),
            lambda: Notification(name="a\rb"),
            lambda: dismiss_notification(""),
            lambda: dismiss_notification("active"),
            lambda: dismiss_notification("a/b"),
        )
    ),
    (
        "A `push_many` name that has more than 32 characters",
        lambda: push_apps("a" * 31, [_app()] * 11),
        ValueError,
    ),
    # Combinations.
    (
        "`text_blink_ms` together with `text_fade_ms`",
        lambda: Payload(text_blink_ms=1, text_fade_ms=1),
        ValueError,
    ),
    (
        '`text_color` other than `"palette"` together with',
        lambda: Payload(text=[TextFragment(text="a")], text_color="#FF0000"),
        ValueError,
    ),
    (
        "`background_color` together with an `effect`",
        lambda: Payload(background_color="#FF0000", effect="Fade"),
        ValueError,
    ),
    (
        "A `layout` together with any field of a payload but `duration_ms`",
        lambda: Payload(layout=_regions(1), text="x"),
        ValueError,
    ),
    (
        "A `LayoutRegion` with none or more than one of",
        lambda: _region(text="x", icon="y"),
        ValueError,
    ),
    (
        "A `LayoutRegion` with none or more than one of",
        lambda: LayoutRegion(id="a", box=_BOX),
        ValueError,
    ),
    (
        "an empty list of fragments, an empty drawing or an empty `id`",
        lambda: _region(text=[]),
        ValueError,
    ),
    (
        "an empty list of fragments, an empty drawing or an empty `id`",
        lambda: LayoutRegion(id="", box=_BOX, progress=1),
        ValueError,
    ),
    (
        "`text_case`, `text_blink_ms`, `text_fade_ms`, `scroll` or `repeat` in a",
        lambda: _region(icon="x", scroll="loop"),
        ValueError,
    ),
    (
        "`font` on an icon, a chart or a progress bar, or `track_color`",
        lambda: _region(icon="x", font="small"),
        ValueError,
    ),
    (
        "`font` on an icon, a chart or a progress bar, or `track_color`",
        lambda: _region(text="x", track_color="#fff"),
        ValueError,
    ),
    (
        "A `palette`, `palette_blend`, `palette_span`, `palette_speed` or",
        lambda: _region(icon="x", palette="Ocean"),
        ValueError,
    ),
    (
        "A `palette`, `palette_blend`, `palette_span`, `palette_speed` or",
        lambda: _region(text="x", palette_span=3),
        ValueError,
    ),
    (
        "A `palette`, `palette_blend`, `palette_span`, `palette_speed` or",
        lambda: Layout(regions=_regions(1).regions, palette_speed=1),
        ValueError,
    ),
    (
        "`effect_speed` without an `effect`, and a `background_color` with an",
        lambda: Layout(regions=_regions(1).regions, effect_speed=2),
        ValueError,
    ),
    (
        "`effect_speed` without an `effect`, and a `background_color` with an",
        lambda: Layout(
            regions=_regions(1).regions, background_color="#fff", effect="Fade"
        ),
        ValueError,
    ),
    (
        "`align` or `valign` on a chart, a progress bar or a drawing",
        lambda: _region(progress=1, align="end"),
        ValueError,
    ),
    (
        "`align` or `valign` on a chart, a progress bar or a drawing",
        lambda: _region(icon="x", color="#fff"),
        ValueError,
    ),
    (
        "`align` or `valign` on a chart, a progress bar or a drawing",
        lambda: _region(text="x", text_blink_ms=1, text_fade_ms=1),
        ValueError,
    ),
    (
        "A `Layout` with no region, with more than 16 regions",
        lambda: Layout(regions=[]),
        ValueError,
    ),
    (
        "A `Layout` with no region, with more than 16 regions",
        lambda: _regions(17),
        ValueError,
    ),
    (
        "A `Layout` with no region, with more than 16 regions",
        lambda: _regions(2, ids=False),
        ValueError,
    ),
    (
        "A `LayoutChart` with no value",
        lambda: LayoutChart(values=[]),
        ValueError,
    ),
    (
        "A `LayoutChart` with no value",
        lambda: LayoutChart(values=[1], min=0),
        ValueError,
    ),
    (
        "A `LayoutBox` with a position below 0",
        lambda: LayoutBox(x=-1, y=0, width=1, height=1),
        ValueError,
    ),
    (
        "A `LayoutBox` with a position below 0",
        lambda: LayoutBox(x=0, y=0, width=0, height=1),
        ValueError,
    ),
    (
        "`progress` of a region outside 0 to 100",
        lambda: _region(progress=101),
        ValueError,
    ),
    (
        "`progress` of a region outside 0 to 100",
        lambda: _region(text="x", repeat=1_000_001),
        ValueError,
    ),
    (
        "`scroll=None` in a `LayoutRegion`",
        lambda: _region(text="x", scroll=None),
        ValueError,
    ),
    (
        "`color` together with `kelvin` in `set_moodlight`",
        lambda: update_moodlight(color="#FF0000", kelvin=3000),
        ValueError,
    ),
    *(
        ("A `Sound.station` as the `sound` of a notification", call, ValueError)
        for call in (
            lambda: Notification(sound=Sound.station("radio")),
            lambda: Notification(sound=["ding", Sound.station("radio")]),
        )
    ),
    *(
        ("Colors and `PaletteStop` in one palette", call, ValueError)
        for call in (
            lambda: Payload(palette=["#FF0000", PaletteStop(color="#00FF00", pos=1)]),
            lambda: Payload(palette=_bad([{"color": "#00FF00", "pos": 1}])),
        )
    ),
    # Ranges.
    *(
        ("`text_blink_ms`, `text_fade_ms` and `repeat` outside", call, ValueError)
        for call in (
            lambda: Payload(text_blink_ms=-1),
            lambda: Payload(text_blink_ms=2**31),
            lambda: Payload(text_fade_ms=-1),
            lambda: Payload(text_fade_ms=2**31),
            lambda: Payload(repeat=-1),
            lambda: Payload(repeat=2**31),
            lambda: Scroll(speed=2**31),
            lambda: Scroll(gap=2**31),
            lambda: Scroll(hold_ms=2**31),
        )
    ),
    *(
        ("`duration_ms` and `lifetime_ms` below 0", call, ValueError)
        for call in (
            lambda: Payload(duration_ms=-1),
            lambda: PushedApp(lifetime_ms=-1),
        )
    ),
    *(
        (
            "A `duration_ms` or `lifetime_ms` above 2147483647 ms for a clock",
            call,
            UnsupportedFeatureError,
        )
        for call in (
            lambda: _refused_on(
                ESP32_CAPABILITIES,
                push_app("a", PushedApp(text="a", duration_ms=2**31)),
            ),
            lambda: _refused_on(
                _ESP32S3,
                push_app("a", PushedApp(text="a", lifetime_ms=timedelta(days=25))),
            ),
            lambda: _refused_on(
                TC002_CAPABILITIES,
                push_apps("a", [_app(), PushedApp(text="a", lifetime_ms=2**31)]),
            ),
            lambda: _refused_on(
                TC002_CAPABILITIES,
                send_notification(Notification(text="a", duration_ms=2**31)),
            ),
        )
    ),
    *(
        ("`progress` above 100 or below -2147483648", call, ValueError)
        for call in (
            lambda: Payload(progress=101),
            lambda: Payload(progress=-(2**31) - 1),
        )
    ),
    *(
        ("`bar_chart` and `line_chart` with more than 16 values", call, ValueError)
        for call in (
            lambda: Payload(bar_chart=list(range(17))),
            lambda: Payload(line_chart=list(range(17))),
            lambda: Payload(bar_chart=[2**31]),
        )
    ),
    *(
        ("An offset, a position, a size or a radius beyond 32 bits", call, ValueError)
        for call in (
            lambda: Payload(text_offset_x=2**31),
            lambda: Payload(icon_offset_x=-(2**31) - 1),
            lambda: DrawPixel(x=2**31, y=0),
            lambda: Drawing().circle(0, 0, 2**31),
            lambda: DrawBitmap(x=0, y=0, w=0, h=1, data=b""),
        )
    ),
    *(
        ("`effect_speed` and the `speed` of `set_overlay`", call, ValueError)
        for call in (
            lambda: Payload(effect_speed=0.09),
            lambda: Payload(effect_speed=10.1),
            lambda: update_overlay(speed=0.09),
            lambda: update_overlay(speed=10.1),
        )
    ),
    *(
        ("`palette_speed` outside 0 to 10", call, ValueError)
        for call in (
            lambda: Payload(palette_speed=-1),
            lambda: Payload(palette_speed=10.1),
            lambda: Payload(palette_span=-1),
            lambda: Payload(palette_span=65536),
        )
    ),
    *(
        ("A `duration` of `device.sleep` that is 0, negative", call, ValueError)
        for call in (
            lambda: sleep_device(0),
            lambda: sleep_device(-1),
            lambda: sleep_device(timedelta(0)),
            lambda: sleep_device(timedelta(microseconds=999)),
        )
    ),
    *(
        ("A `duration` of `device.sleep` above 2147483647 ms", call, ValueError)
        for call in (
            lambda: sleep_device(2**31),
            lambda: sleep_device(timedelta(milliseconds=2**31)),
        )
    ),
    *(
        ("A `duration` of `device.sleep` that is a `bool`", call, ValueError)
        for call in (
            lambda: sleep_device(True),
            lambda: sleep_device(1.0),  # type: ignore[arg-type]
            lambda: sleep_device("1000"),  # type: ignore[arg-type]
            lambda: sleep_device(None),  # type: ignore[arg-type]
            lambda: sleep_device(timedelta(microseconds=1500)),
        )
    ),
    *(
        ("An indicator other than 1, 2 and 3", call, ValueError)
        for call in (
            lambda: set_indicator(0, color="#FF0000"),
            lambda: clear_indicator(4),
            lambda: set_indicator(1, blink_ms=-1),
            lambda: set_indicator(1, blink_ms=65536),
            lambda: set_indicator(1, fade_ms=65536),
        )
    ),
    *(
        ("A `kelvin` outside 1000 to 40000", call, ValueError)
        for call in (
            lambda: update_moodlight(kelvin=999),
            lambda: update_moodlight(kelvin=40001),
            lambda: update_moodlight(brightness=-1),
            lambda: update_moodlight(brightness=256),
        )
    ),
    *(
        ("A color with a channel outside 0 to 255", call, ValueError)
        for call in (
            lambda: Color(256, 0, 0),
            lambda: Color.from_int(2**24),
            lambda: Color.from_hex("red"),
            lambda: Hsv(0, 101, 0),
            lambda: Hsv(0, 0, 101),
            lambda: Hsv(2**31, 0, 0),
        )
    ),
    *(
        ("A list of sounds with no entry or with more than four", call, ValueError)
        for call in (
            lambda: Notification(sound=[]),
            lambda: Notification(sound=["a"] * 5),
        )
    ),
    # Empty content.
    *(
        (
            "`notifications.send` of a `Notification` that holds nothing",
            call,
            ValueError,
        )
        for call in (
            lambda: send_notification(Notification()),
            lambda: send_notification(Notification(text="", duration_ms=1000)),
            lambda: send_notification(Notification(progress=-1)),
        )
    ),
    *(
        ("`apps.push` of a `PushedApp` that holds nothing", call, ValueError)
        for call in (
            lambda: push_app("a", PushedApp()),
            lambda: push_app("a", PushedApp(lifetime_ms=1000)),
            lambda: push_app("a", PushedApp(progress=-1)),
        )
    ),
    *(
        ("`apps.push_many` with an empty list", call, ValueError)
        for call in (
            lambda: push_apps("a", []),
            lambda: push_apps("a", _bad("text")),
            lambda: push_apps("a", _bad(_app())),
            lambda: push_apps("a", [PushedApp()]),
        )
    ),
    *(
        ("`DrawPixels` without a point", call, ValueError)
        for call in (
            lambda: DrawPixels(color=None, points=[]),
            lambda: DrawBitmap(x=0, y=0, w=2, h=1, data=b"\x00" * 5),
            lambda: DrawBitmap(x=0, y=0, w=2, h=1, data=["#FF0000"]),
        )
    ),
    # Types.
    *(
        ("A `disabled` or `order` of `set_order` that is no `list`", call, ValueError)
        for call in (
            lambda: set_app_order(_bad("Date"), []),
            lambda: set_app_order(_bad(b"Date"), []),
            lambda: set_app_order(_bad({"Date"}), []),
            lambda: set_app_order(_bad(frozenset({"Date"})), []),
            lambda: set_app_order(_bad({"Date": 1}), []),
            lambda: set_app_order(_bad(None), []),
            lambda: set_app_order(_bad(n for n in ["Date"]), []),
            lambda: set_app_order([], _bad("Date")),
            lambda: set_app_order([], _bad({"Date"})),
            lambda: set_app_order([], _bad(n for n in ["Date"])),
        )
    ),
    *(
        ("An element of `disabled` or `order` that is no `str`", call, ValueError)
        for call in (
            lambda: set_app_order([_bad(1)], []),
            lambda: set_app_order([_bad(None)], []),
            lambda: set_app_order([], [_bad(True)]),
            lambda: set_app_order([], [_bad(["a"])]),
            lambda: set_app_order([], [_bad(b"a")]),
        )
    ),
    *(
        ("An `enabled` of `set_enabled` that is no `bool`", call, ValueError)
        for call in (
            lambda: set_app_enabled("a", _bad(1)),
            lambda: set_app_enabled("a", _bad(0)),
            lambda: set_app_enabled("a", _bad("true")),
            lambda: set_app_enabled("a", _bad(None)),
        )
    ),
    *(
        ("A `fast` of `show` that is no `bool`", call, ValueError)
        for call in (
            lambda: show_app("a", fast=_bad(1)),
            lambda: show_app("a", fast=_bad(0)),
            lambda: show_app("a", fast=_bad("true")),
            lambda: show_app("a", fast=_bad(None)),
        )
    ),
    *(
        ("A value of another type than the field takes", call, ValueError)
        for call in (
            lambda: Payload(text=None),
            lambda: Payload(progress=_bad(1.5)),
            lambda: Payload(progress=_bad(True)),
            lambda: Payload(text_in_front=_bad("yes")),
            lambda: Payload.model_validate({"unknown": 1}),
        )
    ),
    *(
        ("A `duration_ms` or `lifetime_ms` that is a `float`", call, ValueError)
        for call in (
            lambda: Payload(duration_ms=_bad(1.5)),
            lambda: PushedApp(lifetime_ms=_bad(1.5)),
            lambda: Payload(duration_ms=timedelta(microseconds=1500)),
            lambda: PushedApp(lifetime_ms=timedelta(microseconds=1)),
        )
    ),
    *(
        ("An argument that is no `PushedApp`, no `Notification`", call, ValueError)
        for call in (
            lambda: push_app("a", _bad(Notification(text="Hi"))),
            lambda: send_notification(_bad(Payload(text="Hi"))),
            lambda: dismiss_notification(_bad(1)),
        )
    ),
    *(
        ('`"palette"` as a draw color', call, ValueError)
        for call in (
            lambda: DrawPixel(x=0, y=0, color="palette"),
            lambda: Payload(background_color="palette"),
            lambda: Payload(progress_track_color="palette"),
        )
    ),
    *(
        ("`icon_data_url` of an image that is no GIF or JPEG", call, ValueError)
        for call in (
            lambda: icon_data_url(b"\x89PNG\r\n\x1a\n"),
            lambda: icon_data_url(b""),
            lambda: icon_data_url(b"GIF89a" + bytes(2 * 1024 * 1024)),
        )
    ),
    *(
        ("`icon_data_url` of a `str`", call, TypeError)
        for call in (
            lambda: icon_data_url(_bad("icon.gif")),
            lambda: Drawing().add(_bad(1)),
            lambda: Drawing([_bad(1)]),
        )
    ),
    (
        "A word that a field does not take",
        lambda: PushedApp(lifetime_expiry=_bad("hide")),
        ValueError,
    ),
    *(
        ("A host, port, user name, password, timeout", call, error)
        for call, error in (
            (lambda: AwtrixClient(""), ValueError),
            (lambda: AwtrixClient("awtrix.local", port=0), ValueError),
            (lambda: AwtrixClient("awtrix.local", timeout=0), ValueError),
            (lambda: AwtrixClient("awtrix.local", max_retries=-1), ValueError),
            (lambda: AwtrixClient("awtrix.local", username="a"), ValueError),
            (lambda: AwtrixClient("awtrix.local", timeout=_bad("1")), TypeError),
            (lambda: AwtrixClient("awtrix.local", port=_bad("80")), TypeError),
        )
    ),
    # Settings of the built-in apps.
    *(
        ("`changes` of `update_builtin_config` that is no mapping", call, ValueError)
        for call in (
            lambda: update_builtin_config("Time", _bad(None)),
            lambda: update_builtin_config("Time", _bad("time24h")),
            lambda: update_builtin_config("Time", _bad([("time24h", False)])),
            lambda: update_builtin_config("Time", {}),
            lambda: update_builtin_config("Time", {"weekdayBar": {}}),
            lambda: update_builtin_config("Time", {"": False}),
            lambda: update_builtin_config("Time", {_bad(1): False}),
            lambda: update_builtin_config("Time", {"weekdayBar..show": False}),
            lambda: update_builtin_config("Time", {".show": False}),
            lambda: update_builtin_config(
                "Time", {"weekdayBar.show": False, "weekdayBar": {"show": True}}
            ),
            lambda: update_builtin_config(
                "Time", {"weekdayBar": False, "weekdayBar.show": True}
            ),
        )
    ),
    *(
        (
            "A value in `changes` of `update_builtin_config` that is a `float`",
            call,
            ValueError,
        )
        for call in (
            lambda: update_builtin_config("Time", {"timeMode": 1.0}),
            lambda: update_builtin_config("Time", {"timeColor": 1.5}),
            lambda: update_builtin_config("Time", {"timeColor": float("nan")}),
            lambda: update_builtin_config("Time", {"timeColor": [255, 0, 0]}),
            lambda: update_builtin_config("Time", {"timeColor": ["HSV", 0, 100, 100]}),
            lambda: update_builtin_config("Time", {"time24h": b"x"}),
            lambda: update_builtin_config("Time", {"weekdayBar.weekendDays": {"a"}}),
        )
    ),
    *(
        (
            "A whole number in `changes` of `update_builtin_config` below 0",
            call,
            ValueError,
        )
        for call in (
            lambda: update_builtin_config("Time", {"timeColor": -1}),
            lambda: update_builtin_config("Time", {"timeColor": 16777216}),
            lambda: update_builtin_config("Time", {"timeMode": 2**32 + 5}),
            lambda: update_builtin_config("Time", {"timeMode": -1}),
        )
    ),
    # Changing the settings of the clock.
    *(
        (
            "An `update` of `settings.update` that is no `SettingsUpdate`",
            call,
            ValueError,
        )
        for call in (
            lambda: update_settings(_bad(None)),
            lambda: update_settings(_bad({"brightness": 5})),
            lambda: update_settings(_bad(Settings(brightness=5))),
            lambda: update_settings(SettingsUpdate()),
        )
    ),
    *(
        ("A `scroll` or a weekday bar of an update that is an object", call, ValueError)
        for call in (
            lambda: update_settings(SettingsUpdate(scroll=Scroll())),
            lambda: update_settings(SettingsUpdate(weekday_bar=WeekdayBarUpdate())),
            lambda: update_settings(
                SettingsUpdate(brightness=5, date_weekday_bar=WeekdayBarUpdate())
            ),
        )
    ),
    *(
        ("A word outside the literal types of `SettingsUpdate`", call, ValidationError)
        for call in (
            lambda: SettingsUpdate(time_separator_mode=_bad("BLINK")),
            lambda: SettingsUpdate(date_order=_bad("daymonthyear")),
            lambda: SettingsUpdate(scroll=_bad("LOOP")),
            lambda: WeekdayBarUpdate(weekend_days=_bad(["Sunday"])),
        )
    ),
    *(
        ("An `app_duration_ms` above 9223372036854775807", call, ValidationError)
        for call in (
            lambda: SettingsUpdate(app_duration_ms=2**63),
            lambda: SettingsUpdate(gamma=3.4028235677973366e38),
            lambda: SettingsUpdate(gamma=1e39),
        )
    ),
    (
        "`Settings.to_update` of settings that hold `null`",
        lambda: Settings.model_validate({"brightness": None}).to_update(),
        ValueError,
    ),
    (
        "`Settings.to_update` of settings that hold `null`",
        lambda: Settings.model_validate({"scroll": {"mode": None}}).to_update(),
        ValueError,
    ),
    (
        "`Settings.to_update` of settings that hold `null`",
        lambda: Settings.model_validate({"dateOrder": "someNewWord"}).to_update(),
        ValidationError,
    ),
    *(
        ("`settings.reset()` without `confirm=True`", call, ConfirmationRequiredError)
        for call in (
            lambda: reset_settings(),
            lambda: reset_settings(confirm=False),
            lambda: reset_settings(confirm=_bad(1)),
            lambda: reset_settings(confirm=_bad("yes")),
            lambda: reset_settings(confirm=_bad(None)),
        )
    ),
    *(
        (
            "`maintenance.factory_reset()` without `confirm=True`",
            call,
            ConfirmationRequiredError,
        )
        for call in (
            lambda: factory_reset_device(),
            lambda: factory_reset_device(confirm=False),
            lambda: factory_reset_device(confirm=_bad(1)),
            lambda: factory_reset_device(confirm=_bad("yes")),
            lambda: factory_reset_device(confirm=_bad(None)),
        )
    ),
    *(
        (
            "`maintenance.restore()` without `confirm=True`",
            call,
            ConfirmationRequiredError,
        )
        for call in (
            lambda: restore_backup(b"x", "backup.zip"),
            lambda: restore_backup(b"x", "backup.zip", confirm=False),
            lambda: restore_backup(b"x", "backup.zip", confirm=_bad(1)),
            lambda: restore_backup(b"x", "backup.zip", confirm=_bad("yes")),
            lambda: restore_backup(b"x", "backup.zip", confirm=_bad(None)),
        )
    ),
    *(
        (
            "A `maintenance.restore` of a `backup` that is neither a path",
            call,
            ValueError,
        )
        for call in (
            lambda: read_backup(_bad(5)),
            lambda: read_backup(_bad(None)),
            lambda: read_backup(_bad(["a"])),
            lambda: read_backup(Path()),
            lambda: read_backup("a\nb.zip"),
            lambda: read_backup('a"b.zip'),
            _unix_path(lambda: read_backup("a\\b.zip")),
            lambda: restore_backup(_bad("text"), "backup.zip", confirm=True),
            lambda: restore_backup(b"x", "", confirm=True),
            lambda: restore_backup(b"x", _bad(None), confirm=True),
        )
    ),
    *(
        (
            "`maintenance.update_firmware()` without `confirm=True`",
            call,
            ConfirmationRequiredError,
        )
        for call in (
            lambda: update_firmware(b"x", "firmware.bin"),
            lambda: update_firmware(b"x", "firmware.bin", confirm=False),
            lambda: update_firmware(b"x", "firmware.bin", confirm=_bad(1)),
            lambda: update_firmware(b"x", "firmware.bin", confirm=_bad("yes")),
            lambda: update_firmware(b"x", "firmware.bin", confirm=_bad(None)),
        )
    ),
    *(
        (
            "A `maintenance.update_firmware` of an `image` that is neither a path",
            call,
            ValueError,
        )
        for call in (
            lambda: resolve_image(_bad(5), None),
            lambda: resolve_image(_bad(None), None),
            lambda: resolve_image(_bad(["a"]), None),
            lambda: resolve_image(Path(), None),
            lambda: resolve_image("a\nb.bin", None),
            lambda: resolve_image('a"b.bin', None),
            _unix_path(lambda: resolve_image("a\\b.bin", None)),
            lambda: resolve_image(b"x", ""),
            lambda: resolve_image(b"x", 'a"b'),
            lambda: resolve_image(b"x", _bad(5)),
            lambda: update_firmware(_bad("text"), "firmware.bin", confirm=True),
            lambda: update_firmware(b"x", "", confirm=True),
            lambda: firmware_name("other.bin", "firmware-awtrix-ng.bin"),
        )
    ),
    *(
        (
            "A `timeout` or `interval` of `maintenance.update_firmware`",
            lambda arguments=arguments: check_firmware_arguments(**arguments),
            error,
        )
        for arguments, error in (
            ({"timeout": True, "interval": 1.0}, TypeError),
            ({"timeout": 10.0, "interval": "1"}, TypeError),
            ({"timeout": 0, "interval": 1.0}, ValueError),
            ({"timeout": 10.0, "interval": math.nan}, ValueError),
            ({"timeout": math.inf, "interval": 1.0}, ValueError),
            ({"timeout": 10.0, "interval": -1}, ValueError),
        )
    ),
    (
        "An `image` of `maintenance.update_firmware` of more than 8 MiB",
        lambda: check_image_size(8 * 1024 * 1024 + 1, "tc002"),
        PayloadTooLargeError,
    ),
    # Radio stations.
    *(
        ("`stations` of `audio.stations.replace` that is no `list`", call, ValueError)
        for call in (
            lambda: replace_stations(_bad("stations")),
            lambda: replace_stations(_bad(b"stations")),
            lambda: replace_stations(_bad({"name": "A", "url": "http://a.invalid/"})),
            lambda: replace_stations(_bad({_STATION.name})),
            lambda: replace_stations(_bad(s for s in [_STATION])),
            lambda: replace_stations(_bad(None)),
        )
    ),
    *(
        ("An entry of `stations` that is no `RadioStation`", call, ValueError)
        for call in (
            lambda: replace_stations(_bad([None])),
            lambda: replace_stations(_bad([{"name": "A", "url": "http://a.invalid/"}])),
            lambda: replace_stations([RadioStation()]),
            lambda: replace_stations([RadioStation(name="A")]),
            lambda: replace_stations([RadioStation(url="http://a.invalid/")]),
            lambda: replace_stations([RadioStation.model_construct(**_NUMBER_NAME)]),
        )
    ),
    *(
        ("A name or URL of a station with a control character", call, ValueError)
        for call in (
            lambda: replace_stations(
                [RadioStation(name="A\tB", url="http://a.invalid/")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A", url="http://a.invalid/\n")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A\x00", url="http://a.invalid/")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A", url="http://a.invalid/\x1b")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A\ud800", url="http://a.invalid/")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A", url="http://a.invalid/\udc00")]
            ),
            lambda: replace_stations(
                [RadioStation(name="A\x1f", url="http://a.invalid/")]
            ),
        )
    ),
    # Playing and stopping sounds.
    *(
        ("A `sound` of `audio.play` that is `None` or an empty text", call, ValueError)
        for call in (
            lambda: play_sound(_bad(None)),
            lambda: play_sound(""),
        )
    ),
    *(
        ("A `sound` of `audio.play` that is no sound", call, ValueError)
        for call in (
            lambda: play_sound([]),
            lambda: play_sound(()),
            lambda: play_sound(["a"] * 5),
            lambda: play_sound(_bad([["a"]])),
            lambda: play_sound(_bad([5])),
            lambda: play_sound(["a", Sound.station("x")]),
            lambda: play_sound(_bad(5)),
            lambda: play_sound(_bad(True)),
            lambda: play_sound(_bad(b"a")),
            lambda: play_sound(_bad({"file": "a"})),
        )
    ),
    *(
        ("A `group` of `audio.stop` other than", call, ValueError)
        for call in (
            lambda: stop_audio(_bad("x")),
            lambda: stop_audio(_bad("ALERT")),
            lambda: stop_audio(_bad("")),
            lambda: stop_audio(_bad(True)),
            lambda: stop_audio(_bad(1)),
        )
    ),
    *(
        ("A `source` of `audio.play_clip` that is empty", call, ValueError)
        for call in (
            lambda: play_clip(b""),
            lambda: play_clip(bytearray()),
            lambda: play_clip(memoryview(b"")),
            lambda: play_clip(_bad("RIFF")),
            lambda: play_clip(_bad(None)),
            lambda: play_clip(_bad(5)),
            lambda: _read_clip(_bad(5)),
            lambda: _read_clip(_bad(None)),
            lambda: _read_clip(_bad(["a"])),
        )
    ),
    ("An `audio.play_clip` of more than 2 MiB", _clip_too_large, PayloadTooLargeError),
    # The speech voice.
    *(
        ("A `source` of `speech.upload_voice` that is empty", call, ValueError)
        for call in (
            lambda: upload_speech_voice(b""),
            lambda: upload_speech_voice(bytearray()),
            lambda: upload_speech_voice(memoryview(b"")),
            lambda: upload_speech_voice(_bad("RIFF")),
            lambda: upload_speech_voice(_bad(None)),
            lambda: upload_speech_voice(_bad(5)),
            lambda: _read_clip(_bad(5)),
            lambda: _read_clip(_bad(None)),
        )
    ),
    (
        "A `speech.upload_voice` whose body, counted with its multipart framing",
        _speech_voice_too_large,
        PayloadTooLargeError,
    ),
    # The activation.
    *(
        (
            "A `consent` of `activation.set` that is not exactly `True` or `False`",
            call,
            ValueError,
        )
        for call in (
            lambda: set_activation(_bad(1)),
            lambda: set_activation(_bad(0)),
            lambda: set_activation(_bad("true")),
            lambda: set_activation(_bad(None)),
        )
    ),
    # The script sign-in.
    *(
        (
            "A `name` of `oauth.get`, `oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: get_sign_in(""),
            lambda: get_sign_in("a/b"),
            lambda: get_sign_in(".."),
            lambda: get_sign_in("a.b"),
            lambda: get_sign_in("a" * 33),
            lambda: get_sign_in("active"),
            lambda: get_sign_in(_bad(None)),
            lambda: get_sign_in(_bad(5)),
            lambda: sign_out(""),
            lambda: sign_out("a/b"),
            lambda: sign_out("order"),
            lambda: sign_out(_bad(None)),
            lambda: set_client("", client_id="a"),
            lambda: set_client("a/b", client_id="a"),
            lambda: set_client(_bad(None), client_id="a"),
            lambda: start_sign_in(""),
            lambda: start_sign_in("a/b"),
            lambda: start_sign_in("next"),
            lambda: start_sign_in(_bad(None)),
            lambda: finish_sign_in("", code="c", state="s"),
            lambda: finish_sign_in("a/b", code="c", state="s"),
            lambda: finish_sign_in("order", code="c", state="s"),
            lambda: finish_sign_in(_bad(None), code="c", state="s"),
        )
    ),
    *(
        (
            "A `code` or `state` of `oauth.finish` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: finish_sign_in("a", code=_bad(5), state="s"),
            lambda: finish_sign_in("a", code="c", state=_bad(None)),
            lambda: finish_sign_in("a", code="", state="s"),
            lambda: finish_sign_in("a", code="c", state=SecretStr("")),
            lambda: finish_sign_in("a", code="a" * 4097, state="s"),
            lambda: finish_sign_in("a", code="c", state="a" * 4097),
            lambda: finish_sign_in("a", code="\ud800", state="s"),
            lambda: finish_sign_in("a", code="c", state="\ud800"),
            lambda: finish_sign_in("a", code="**********", state="s"),
            lambda: finish_sign_in("a", code="c", state=SecretStr("**********")),
        )
    ),
    (
        "An `oauth.finish` whose body has more than 8192 bytes",
        _finish_too_large,
        PayloadTooLargeError,
    ),
    *(
        (
            "A `client_id` or `client_secret` of `oauth.set_client` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: set_client("a", client_id=_bad(5)),
            lambda: set_client("a", client_id=_bad(b"x")),
            lambda: set_client("a", client_secret=_bad(5)),
            lambda: set_client("a", client_id=""),
            lambda: set_client("a", client_id="a" * 4097),
            lambda: set_client("a", client_secret="a" * 4097),
            lambda: set_client("a", client_id="\ud800"),
            lambda: set_client("a", client_secret="\ud800"),
        )
    ),
    *(
        (
            "A `client_secret` of `oauth.set_client` that is empty",
            call,
            ValueError,
        )
        for call in (
            lambda: set_client("a", client_secret=""),
            lambda: set_client("a", client_secret=SecretStr("")),
            lambda: set_client("a", client_secret="**********"),
        )
    ),
    *(
        (
            "A `clear_secret` of `oauth.set_client` that is not `True` or `None`",
            call,
            ValueError,
        )
        for call in (
            lambda: set_client("a", clear_secret=_bad(False)),
            lambda: set_client("a", clear_secret=_bad(1)),
            lambda: set_client("a", client_secret="s", clear_secret=True),
        )
    ),
    *(
        (
            "An `oauth.set_client` call that gives no `client_id`, no `client_secret` and no `clear_secret`",
            call,
            ValueError,
        )
        for call in (lambda: set_client("a"), lambda: set_client("a", client_id=None))
    ),
    (
        "An `oauth.set_client` whose body has more than 8192 bytes",
        _sign_in_too_large,
        PayloadTooLargeError,
    ),
    (
        "`oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` with a client that was made without `allow_web_ui_routes=True`",
        _sign_out_without_the_option,
        WebUiRoutesDisabledError,
    ),
    (
        "`oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` with a client that was made without `allow_web_ui_routes=True`",
        _set_client_without_the_option,
        WebUiRoutesDisabledError,
    ),
    (
        "`oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` with a client that was made without `allow_web_ui_routes=True`",
        _start_without_the_option,
        WebUiRoutesDisabledError,
    ),
    (
        "`oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` with a client that was made without `allow_web_ui_routes=True`",
        _finish_without_the_option,
        WebUiRoutesDisabledError,
    ),
    # The API keys.
    *(
        (
            "A `name` of `secrets.get`, `secrets.set` or `secrets.delete` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: get_secret_keys(""),
            lambda: get_secret_keys("a/b"),
            lambda: get_secret_keys(".."),
            lambda: get_secret_keys("a.b"),
            lambda: get_secret_keys("a" * 33),
            lambda: get_secret_keys("active"),
            lambda: get_secret_keys(_bad(None)),
            lambda: get_secret_keys(_bad(5)),
            lambda: delete_secret("", "k"),
            lambda: delete_secret("a/b", "k"),
            lambda: delete_secret("order", "k"),
            lambda: delete_secret(_bad(None), "k"),
            lambda: set_secrets("", {"k": "v"}),
            lambda: set_secrets("a/b", {"k": "v"}),
            lambda: set_secrets("next", {"k": "v"}),
            lambda: set_secrets(_bad(None), {"k": "v"}),
        )
    ),
    *(
        (
            "A `key` of `secrets.delete`, or a key of the `values` of `secrets.set`, that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: delete_secret("a", ""),
            lambda: delete_secret("a", "1a"),
            lambda: delete_secret("a", "a" * 25),
            lambda: delete_secret("a", "a.b"),
            lambda: delete_secret("a", "a/b"),
            lambda: delete_secret("a", "a-b"),
            lambda: delete_secret("a", _bad(None)),
            lambda: delete_secret("a", _bad(5)),
            lambda: set_secrets("a", {"": "v"}),
            lambda: set_secrets("a", {"1a": "v"}),
            lambda: set_secrets("a", {"a" * 25: "v"}),
            lambda: set_secrets("a", {"a.b": "v"}),
            lambda: set_secrets("a", {"a/b": "v"}),
            lambda: set_secrets("a", {_bad(5): "v"}),
        )
    ),
    *(
        (
            "A `values` of `secrets.set` that is no mapping",
            call,
            ValueError,
        )
        for call in (
            lambda: set_secrets("a", _bad(None)),
            lambda: set_secrets("a", _bad([("k", "v")])),
            lambda: set_secrets("a", _bad("k")),
            lambda: set_secrets("a", {}),
        )
    ),
    *(
        (
            "A value in the `values` of `secrets.set` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: set_secrets("a", {"k": _bad(5)}),
            lambda: set_secrets("a", {"k": _bad(None)}),
            lambda: set_secrets("a", {"k": "a" * 513}),
            lambda: set_secrets("a", {"k": "ä" * 257}),
            lambda: set_secrets("a", {"k": "a\tb"}),
            lambda: set_secrets("a", {"k": "a\nb"}),
            lambda: set_secrets("a", {"k": "a\x7fb"}),
            lambda: set_secrets("a", {"k": "\ud800"}),
            lambda: set_secrets("a", {"k": "**********"}),
        )
    ),
    (
        "A `secrets.set` whose body has more than 16384 bytes",
        _secrets_too_large,
        PayloadTooLargeError,
    ),
    (
        "`secrets.set` or `secrets.delete` with a client that was made without `allow_web_ui_routes=True`",
        _set_secrets_without_the_option,
        WebUiRoutesDisabledError,
    ),
    (
        "`secrets.set` or `secrets.delete` with a client that was made without `allow_web_ui_routes=True`",
        _delete_secret_without_the_option,
        WebUiRoutesDisabledError,
    ),
    # Melodies.
    *(
        (
            "A `name` of `audio.melodies.save` and `audio.melodies.delete`",
            call,
            ValueError,
        )
        for call in (
            lambda: save_melody("", "d=4:e"),
            lambda: save_melody("a" * 25, "d=4:e"),
            lambda: save_melody("a b", "d=4:e"),
            lambda: save_melody("a.b", "d=4:e"),
            lambda: save_melody("a/b", "d=4:e"),
            lambda: save_melody("ä", "d=4:e"),
            lambda: save_melody(_bad(5), "d=4:e"),
            lambda: save_melody(_bad(None), "d=4:e"),
            lambda: save_melody(_bad(True), "d=4:e"),
            lambda: save_melody("a\n", "d=4:e"),
            lambda: delete_melody(""),
            lambda: delete_melody("a" * 25),
            lambda: delete_melody("a b"),
            lambda: delete_melody(_bad(b"a")),
            lambda: delete_melody(_bad(True)),
            lambda: delete_melody("a\n"),
        )
    ),
    *(
        ("An `rtttl` of `audio.melodies.save` that is no `str`", call, ValueError)
        for call in (
            lambda: save_melody("a", _bad(None)),
            lambda: save_melody("a", _bad(5)),
            lambda: save_melody("a", _bad(["d=4:e"])),
            lambda: save_melody("a", _bad(b"d=4:e")),
            lambda: save_melody("a", "d=4:e\ud800"),
        )
    ),
    # MP3 files.
    *(
        (
            "A `name` of `audio.mp3.upload`, `audio.mp3.rename` and `audio.mp3.delete`",
            call,
            ValueError,
        )
        for call in (
            lambda: upload_mp3(b"x", ""),
            lambda: upload_mp3(b"x", "a" * 33),
            lambda: upload_mp3(b"x", "a b"),
            lambda: upload_mp3(b"x", "a.b"),
            lambda: upload_mp3(b"x", "ding.mp3"),
            lambda: upload_mp3(b"x", "ä"),
            lambda: upload_mp3(b"x", "a\n"),
            lambda: upload_mp3(b"x", _bad(None)),
            lambda: upload_mp3(b"x", _bad(5)),
            lambda: delete_mp3(""),
            lambda: delete_mp3("a" * 33),
            lambda: delete_mp3("ding.mp3"),
            lambda: delete_mp3(_bad(b"a")),
            lambda: rename_mp3("a b", "b"),
            lambda: rename_mp3("a", "b.mp3"),
            lambda: rename_mp3(_bad(1), "b"),
            lambda: rename_mp3("a", _bad(None)),
        )
    ),
    *(
        (
            "An `audio.mp3.upload` of bytes without a `name`",
            call,
            ValueError,
        )
        for call in (
            lambda: read_source(b"x", None),
            lambda: read_source(bytearray(b"x"), None),
            lambda: read_source(Path("a b.mp3"), None),
            lambda: read_source(Path("a.b.mp3"), None),
            lambda: read_source(_bad(5), "a"),
            lambda: read_source(_bad(None), "a"),
            lambda: read_source(_bad(["a"]), "a"),
        )
    ),
    # Files.
    *(
        ("A `directory` of `files.list`", call, ValueError)
        for call in (
            lambda: list_files(_bad(None)),
            lambda: list_files(_bad(5)),
            lambda: list_files(_bad(b"/ICONS")),
            lambda: list_files("/ICONS\n"),
            lambda: list_files("/ICONS\x00"),
            lambda: list_files("\\ICONS"),
            lambda: list_files("/a\\b"),
            lambda: list_files("/ICONS/.."),
            lambda: list_files(".."),
            lambda: list_files("/\ud800"),
        )
    ),
    *(
        ("A `directory` of `files.upload`", call, ValueError)
        for call in (
            lambda: upload_file(b"x", "", "a"),
            lambda: upload_file(b"x", "/", "a"),
            lambda: upload_file(b"x", "ICONS", "a"),
            lambda: upload_file(b"x", "/icons", "a"),
            lambda: upload_file(b"x", "/ICONS/", "a"),
            lambda: upload_file(b"x", "/ICONS/sub", "a"),
            lambda: upload_file(b"x", "/SCRIPTS", "a"),
            lambda: upload_file(b"x", _bad(None), "a"),
        )
    ),
    *(
        ("A `filename` of `files.upload`", call, ValueError)
        for call in (
            lambda: upload_file(b"x", "/ICONS", ""),
            lambda: upload_file(b"x", "/ICONS", "."),
            lambda: upload_file(b"x", "/ICONS", ".."),
            lambda: upload_file(b"x", "/ICONS", "a/b"),
            lambda: upload_file(b"x", "/ICONS", "/a"),
            lambda: upload_file(b"x", "/ICONS", "a\\b"),
            lambda: upload_file(b"x", "/ICONS", 'a"b'),
            lambda: upload_file(b"x", "/ICONS", "a\nb"),
            lambda: upload_file(b"x", "/ICONS", "a..b"),
            lambda: upload_file(b"x", "/ICONS", _bad(None)),
            lambda: upload_file(b"x", "/ICONS", _bad(5)),
            lambda: upload_file(b"x", "/MP3", "a"),
            lambda: upload_file(b"x", "/MP3", "a.MP3"),
            lambda: upload_file(b"x", "/MP3", "a b.mp3"),
            lambda: upload_file(b"x", "/MP3", "a" * 33 + ".mp3"),
            lambda: delete_file("/ICONS/"),
            lambda: delete_file("/ICONS/.."),
            lambda: delete_file("/ICONS/a..b"),
            lambda: delete_file("/MP3/a"),
        )
    ),
    *(
        ("A `files.upload` of bytes without a `filename`", call, ValueError)
        for call in (
            lambda: read_file_source(b"x", "/ICONS", None),
            lambda: read_file_source(bytearray(b"x"), "/ICONS", None),
            lambda: read_file_source(Path("a/b/"), "/ICONS", "a/b"),
            lambda: read_file_source(Path(), "/ICONS", None),
            lambda: read_file_source(_bad(5), "/ICONS", "a"),
            lambda: read_file_source(_bad(None), "/ICONS", "a"),
            lambda: read_file_source(_bad(["a"]), "/ICONS", "a"),
        )
    ),
    *(
        ("A `path` of `files.delete`", call, ValueError)
        for call in (
            lambda: delete_file(""),
            lambda: delete_file("/"),
            lambda: delete_file("a.gif"),
            lambda: delete_file("ICONS/a.gif"),
            lambda: delete_file("/ICONS"),
            lambda: delete_file("//ICONS/a.gif"),
            lambda: delete_file("/ICONS//a.gif"),
            lambda: delete_file("/ICONS/sub/a.gif"),
            lambda: delete_file("/icons/a.gif"),
            lambda: delete_file("/SCRIPTS/a"),
            lambda: delete_file("/ICONS/../ICONS/a.gif"),
            lambda: delete_file(_bad(None)),
            lambda: delete_file(_bad(5)),
        )
    ),
    *(
        ("A `path` of `files.download`", call, ValueError)
        for call in (
            lambda: download_file(""),
            lambda: download_file("/"),
            lambda: download_file("/ICONS"),
            lambda: download_file("/ICONS/"),
            lambda: download_file("/icons/a.gif"),
            lambda: download_file("/ICONS//a.gif"),
            lambda: download_file("/ICONS/./a.gif"),
            lambda: download_file("/ICONS/../a.gif"),
            lambda: download_file("/ICONS/a..b"),
            lambda: download_file("/ICONS/a\\b"),
            lambda: download_file("/ICONS/a\nb"),
            lambda: download_file("/radio.json/"),
            lambda: download_file("/Radio.json"),
            lambda: download_file("/device.json"),
            lambda: download_file("/SCRIPTS/a/b/c/d/e/f/g/h.mp3"),
            lambda: download_file(_bad(None)),
            lambda: download_file(_bad(5)),
        )
    ),
    *(
        (
            "A value of `icons.rename`, `icons.set_origin` or `icons.delete_origin`",
            call,
            ValueError,
        )
        for call in (
            lambda: rename_icon(_bad(None), "b.gif"),
            lambda: rename_icon("a.gif", _bad(5)),
            lambda: rename_icon("a\ud800", "b.gif"),
            lambda: set_icon_origin(_bad(None), "h", "s", "c"),
            lambda: set_icon_origin("a.gif", _bad(b"h"), "s", "c"),
            lambda: set_icon_origin("a.gif", "h", _bad(["s"]), "c"),
            lambda: set_icon_origin("a.gif", "h", "s", "c\ud800"),
            lambda: delete_icon_origin(_bad(None)),
            lambda: delete_icon_origin("a\ud800"),
        )
    ),
    (
        "An `icons.set_origin` whose encoded body",
        _origin_too_large,
        PayloadTooLargeError,
    ),
    # Waiting for the clock.
    *(
        (
            "A `timeout`, `interval` or `wait_for_offline` of `device.wait_until_online`",
            lambda arguments=arguments: check_arguments(**arguments),
            error,
        )
        for arguments, error in (
            ({"timeout": True, "interval": 1.0, "wait_for_offline": 0.0}, TypeError),
            ({"timeout": 10.0, "interval": "1", "wait_for_offline": 0.0}, TypeError),
            ({"timeout": 10.0, "interval": 1.0, "wait_for_offline": True}, TypeError),
            ({"timeout": 0, "interval": 1.0, "wait_for_offline": 0.0}, ValueError),
            (
                {"timeout": 10.0, "interval": math.nan, "wait_for_offline": 0},
                ValueError,
            ),
            ({"timeout": 10.0, "interval": 1.0, "wait_for_offline": -1}, ValueError),
            ({"timeout": 10.0, "interval": 1.0, "wait_for_offline": 10.0}, ValueError),
            ({"timeout": -1, "interval": 1.0, "wait_for_offline": 0.0}, ValueError),
            ({"timeout": math.inf, "interval": 1.0, "wait_for_offline": 0}, ValueError),
            ({"timeout": 1e100, "interval": 1.0, "wait_for_offline": 0.0}, ValueError),
            (
                {"timeout": 10.0, "interval": math.inf, "wait_for_offline": 0},
                ValueError,
            ),
            (
                {"timeout": 10.0, "interval": 1.0, "wait_for_offline": math.nan},
                ValueError,
            ),
        )
    ),
    # The log.
    *(
        ("An `after` of `device.logs`", lambda value=value: get_logs(value), ValueError)
        for value in (
            _bad(True),
            _bad(1.0),
            _bad("1"),
            _bad(None),
            _bad(b"1"),
            -1,
            2**32,
        )
    ),
    *(
        (
            "An `interval` or `reconnect_timeout` of `device.follow_logs`",
            lambda arguments=arguments: check_follow_arguments(**arguments),
            error,
        )
        for arguments, error in (
            ({"interval": True, "reconnect_timeout": 1.0, "history": True}, TypeError),
            ({"interval": "1", "reconnect_timeout": 1.0, "history": True}, TypeError),
            ({"interval": 1.0, "reconnect_timeout": True, "history": True}, TypeError),
            ({"interval": 1.0, "reconnect_timeout": "1", "history": True}, TypeError),
            ({"interval": 0, "reconnect_timeout": 1.0, "history": True}, ValueError),
            ({"interval": -1, "reconnect_timeout": 1.0, "history": True}, ValueError),
            ({"interval": 1.0, "reconnect_timeout": 0, "history": True}, ValueError),
            (
                {"interval": 1.0, "reconnect_timeout": math.nan, "history": True},
                ValueError,
            ),
            (
                {"interval": math.inf, "reconnect_timeout": 1.0, "history": True},
                ValueError,
            ),
            (
                {"interval": 1.0, "reconnect_timeout": 1e100, "history": True},
                ValueError,
            ),
        )
    ),
    *(
        (
            "A `history` of `device.follow_logs`",
            lambda value=value: check_follow_arguments(
                interval=1.0, reconnect_timeout=None, history=value
            ),
            TypeError,
        )
        for value in (_bad(1), _bad(0), _bad("yes"), _bad(None))
    ),
    # Scripts.
    *(
        ("A script name that is empty, longer than 32", call, ValueError)
        for call in (
            lambda: get_script_source(""),
            lambda: get_script_source("order"),
            lambda: install_script("active", "x"),
            lambda: install_script("a" * 33, "x"),
            lambda: update_script("a b", "x", expected_source=None),
            lambda: get_script_config("next"),
            lambda: update_script_config("previous", {"a": 1}),
            lambda: get_script_data("order"),
            lambda: update_script_data("a.b", {"a": 1}),
            lambda: get_script_data(5),  # type: ignore[arg-type]
            lambda: list_script_sounds("order"),
            lambda: upload_script_sound("a b", b"ID3", "x"),
            lambda: delete_script_sound("a" * 33, "x"),
            lambda: delete_script_sounds("next"),
            lambda: _remove("previous", True),
        )
    ),
    *(
        (
            "A `sound` of `scripts.sounds.upload` and `scripts.sounds.delete`",
            call,
            ValueError,
        )
        for call in (
            lambda: upload_script_sound("a", b"ID3", ""),
            lambda: upload_script_sound("a", b"ID3", "a" * 33),
            lambda: upload_script_sound("a", b"ID3", "a b"),
            lambda: upload_script_sound("a", b"ID3", "a.b"),
            lambda: upload_script_sound("a", b"ID3", "boost.mp3"),
            lambda: upload_script_sound("a", b"ID3", "BOOST.MP3"),
            lambda: upload_script_sound("a", b"ID3", "ä"),
            lambda: upload_script_sound("a", b"ID3", _bad(None)),
            lambda: delete_script_sound("a", ""),
            lambda: delete_script_sound("a", "a" * 33),
            lambda: delete_script_sound("a", "boost.mp3"),
            lambda: delete_script_sound("a", _bad(5)),
        )
    ),
    *(
        ("A `scripts.sounds.upload` of bytes without a `sound`", call, ValueError)
        for call in (
            lambda: read_source(b"x", None),
            lambda: read_source(Path("a b.mp3"), None),
            lambda: read_source(_bad(5), "a"),
            lambda: read_source(_bad(None), "a"),
        )
    ),
    *(
        ("A `sounds` of `scripts.remove` that is no `bool`", call, ValueError)
        for call in (
            lambda: _remove("a", _bad(0)),
            lambda: _remove("a", _bad("no")),
            lambda: _remove("a", _bad(None)),
        )
    ),
    *(
        ("A `source` of `scripts.install` or `scripts.update`", call, ValueError)
        for call in (
            lambda: install_script("a", 5),  # type: ignore[arg-type]
            lambda: install_script("a", "\ud800"),
            lambda: update_script("a", 5, expected_source=None),  # type: ignore[arg-type]
            lambda: update_script("a", "x", expected_source=5),  # type: ignore[arg-type]
            lambda: update_script("a", "x", expected_source="\ud800"),
        )
    ),
    *(
        ("The `changes` of `scripts.update_config` and", call, ValueError)
        for call in (
            lambda: update_script_config("a", {}),
            lambda: update_script_config("a", [1]),  # type: ignore[arg-type]
            lambda: update_script_data("a", {}),
            lambda: update_script_data("a", ["k"]),  # type: ignore[arg-type]
        )
    ),
    *(
        ("A key in the `changes` of `scripts.update_config`", call, ValueError)
        for call in (
            lambda: update_script_config("a", {5: 1}),  # type: ignore[dict-item]
            lambda: update_script_config("a", {"1a": 1}),
            lambda: update_script_config("a", {"a" * 25: 1}),
            lambda: update_script_config("a", {"a": None}),
            lambda: update_script_config("a", {"a": [1]}),
            lambda: update_script_config("a", {"a": {"b": 1}}),
            lambda: update_script_config("a", {"a": b"x"}),
            lambda: update_script_config("a", {"a": {1}}),
            lambda: update_script_config("a", {"a": (1,)}),
            lambda: update_script_config("a", {"a": math.nan}),
            lambda: update_script_config("a", {"a": math.inf}),
            lambda: update_script_config("a", {"a": "\ud800"}),
            lambda: update_script_config("a", {"a": 10**4400}),
        )
    ),
    *(
        ("A key in the `changes` of `scripts.update_data`", call, ValueError)
        for call in (
            lambda: update_script_data("a", {"": 1}),
            lambda: update_script_data("a", {5: 1}),  # type: ignore[dict-item]
            lambda: update_script_data("a", {"\ud800": 1}),
            lambda: update_script_data("a", {"k": {5: 1}}),
            lambda: update_script_data("a", {"k": [{"\ud800": 1}]}),
        )
    ),
    *(
        ("A NUL in a text or in a key", call, ValueError)
        for call in (
            lambda: update_script_data("a", {"k": "a\x00b"}),
            lambda: update_script_data("a", {"a\x00b": 1}),
            lambda: update_script_data("a", {"k": {"a\x00b": 1}}),
            lambda: update_script_data("a", {"k": ["a\x00b"]}),
        )
    ),
    *(
        ("A whole number in the `changes` of `scripts.update_data`", call, ValueError)
        for call in (
            lambda: update_script_data("a", {"k": 2**63}),
            lambda: update_script_data("a", {"k": -(2**63) - 1}),
            lambda: update_script_data("a", {"k": [2**64]}),
        )
    ),
    *(
        ("A `float` in the `changes` of `scripts.update_data`", call, ValueError)
        for call in (
            lambda: update_script_data("a", {"k": 3.4028234663852888e38}),
            lambda: update_script_data("a", {"k": -3.45e38}),
            lambda: update_script_data("a", {"k": 1e300}),
            lambda: update_script_data("a", {"k": math.nan}),
            lambda: update_script_data("a", {"k": -math.inf}),
        )
    ),
    *(
        (
            "A value in the `changes` of `scripts.update_data` that is nested",
            call,
            ValueError,
        )
        for call in (
            lambda: update_script_data("a", {"k": _nested(15)}),
            lambda: update_script_data("a", {"k": _itself()}),
        )
    ),
    (
        "`changes` of `scripts.update_data` that hold more than",
        _too_many_values,
        ValueError,
    ),
    *(
        ("A `Color`, an `Hsv`, `bytes`", call, ValueError)
        for call in (
            lambda: update_script_data("a", {"k": Color(1, 2, 3)}),
            lambda: update_script_data("a", {"k": Hsv(1, 2, 3)}),
            lambda: update_script_data("a", {"k": b"x"}),
            lambda: update_script_data("a", {"k": {1}}),
            lambda: update_script_data("a", {"k": (1, 2)}),
            lambda: update_script_data("a", {"k": [(1, 2)]}),
            lambda: update_script_data("a", {"k": object()}),
        )
    ),
    (
        "A body of `scripts.update_data` or `scripts.update_config`",
        _data_too_large,
        PayloadTooLargeError,
    ),
    (
        "A body of `scripts.update_data` or `scripts.update_config`",
        _config_too_large,
        PayloadTooLargeError,
    ),
    *(
        ("An `ssid` of `system.configure_wifi` that is no `str`", call, ValueError)
        for call in (
            lambda: wifi_setup_update("", None, None),
            lambda: wifi_setup_update("a" * 33, None, None),
            lambda: wifi_setup_update("ü" * 16 + "a", None, None),
            lambda: wifi_setup_update(_bad(1), None, None),
            lambda: wifi_setup_update(_bad(None), None, None),
        )
    ),
    *(
        ("A `password` of `system.configure_wifi` that is empty", call, ValueError)
        for call in (
            lambda: wifi_setup_update("a", "", None),
            lambda: wifi_setup_update("a", "**********", None),
            lambda: wifi_setup_update("a", _bad(1), None),
            lambda: _configure_wifi(ssid="a", password=""),
        )
    ),
    *(
        ("A `hostname` of `system.configure_wifi` that is empty", call, ValueError)
        for call in (
            lambda: wifi_setup_update("a", None, ""),
            lambda: wifi_setup_update("a", None, "a" * 33),
            lambda: wifi_setup_update("a", None, "kitchen.local"),
            lambda: wifi_setup_update("a", None, "a b"),
            lambda: wifi_setup_update("a", None, "-a"),
            lambda: wifi_setup_update("a", None, "a-"),
            lambda: wifi_setup_update("a", None, "ä"),
            lambda: wifi_setup_update("a", None, _bad(1)),
        )
    ),
    *(
        ("A `reboot` of `system.configure_wifi` that is no `bool`", call, ValueError)
        for call in (
            lambda: _configure_wifi(ssid="a", password=None, reboot=_bad(1)),
            lambda: _configure_wifi(ssid="a", password=None, reboot=_bad("yes")),
            lambda: _configure_wifi(ssid="a", password=None, reboot=_bad(None)),
        )
    ),
    (
        "Values of `system.configure_wifi` of which the `PUT` body",
        lambda: wifi_setup_update("a", "p" * 1100, None),
        ValueError,
    ),
    *(
        (
            "A `timeout` of `discover()` or `discover_async()`",
            lambda value=value: discover(timeout=_bad(value)),
            ValueError,
        )
        for value in (0, -1, math.nan, math.inf, True, "2", 61, 10**400, -(10**400))
    ),
    *(
        (
            "A `broadcast` of `discover()` or `discover_async()`",
            lambda value=value: discover(broadcast=_bad(value)),
            ValueError,
        )
        for value in ("", "clock.example", "::1", 1)
    ),
    *(
        (
            "A `request_port` or `reply_port` of `discover()` or `discover_async()`",
            call,
            ValueError,
        )
        for call in (
            lambda: discover(request_port=0),
            lambda: discover(reply_port=65536),
            lambda: discover(request_port=_bad(True)),
            lambda: discover(request_port=5000, reply_port=5000),
        )
    ),
    (
        "A `timeout` of `discover()` or `discover_async()`",
        lambda: asyncio.run(discover_async(timeout=_bad(0))),
        ValueError,
    ),
    (
        "A `broadcast` of `discover()` or `discover_async()`",
        lambda: asyncio.run(discover_async(broadcast=_bad("clock.example"))),
        ValueError,
    ),
    (
        "A `request_port` or `reply_port` of `discover()` or `discover_async()`",
        lambda: asyncio.run(discover_async(request_port=5000, reply_port=5000)),
        ValueError,
    ),
    *(
        (
            "A `timeout` of `discover_mdns()` or `discover_mdns_async()`",
            call,
            ValueError,
        )
        for call in (
            *(
                lambda value=value: discover_mdns(timeout=_bad(value))
                for value in (0, -1, math.nan, math.inf, True, "2", 61, 10**400)
            ),
            lambda: asyncio.run(discover_mdns_async(timeout=_bad(0))),
        )
    ),
    (
        "`discover_mdns()` called in a thread that already runs an event loop",
        lambda: asyncio.run(_discover_mdns_in_a_loop()),
        DiscoveryError,
    ),
    (
        "`discover_mdns()` or `discover_mdns_async()` without the package `zeroconf`",
        lambda: _discover_mdns_without_zeroconf(),
        ImportError,
    ),
    # Script host.
    *(
        (
            "An `include_secrets` of `script_host.status` that is no `bool`",
            call,
            ValueError,
        )
        for call in (
            lambda: get_script_host(include_secrets=_bad(1)),
            lambda: get_script_host(include_secrets=_bad("yes")),
            lambda: get_script_host(include_secrets=_bad(None)),
        )
    ),
    *(
        (
            "An `act` of `script_host.act` that is no `str`",
            call,
            error,
        )
        for call, error in (
            (lambda: act_script_host(_bad(None), "next"), TypeError),
            (lambda: act_script_host(_bad(b"key"), "next"), TypeError),
            (lambda: act_script_host("key", _bad(None)), TypeError),
            (lambda: act_script_host("key", _bad(5)), TypeError),
            (lambda: act_script_host("", "next"), ValueError),
            (lambda: act_script_host("a b", "next"), ValueError),
            (lambda: act_script_host("a\nb", "next"), ValueError),
            (lambda: act_script_host("a\x00b", "next"), ValueError),
            (lambda: act_script_host("k\u00fc", "next"), ValueError),
            (lambda: act_script_host("key", ""), ValueError),
            (lambda: act_script_host("key", "next", {"act": "x"}), ValueError),
            (lambda: act_script_host("key", "next", {"key": "x"}), ValueError),
            (lambda: act_script_host("key", "next", {"x": object()}), ValueError),
            (lambda: act_script_host("key", "next", {"x": float("nan")}), ValueError),
        )
    ),
    # Gamepad.
    *(
        (
            "A `slot` of `gamepad.forget` that is no `int`",
            call,
            ValueError,
        )
        for call in (
            lambda: forget_gamepad(_bad(True)),
            lambda: forget_gamepad(_bad(1.0)),
            lambda: forget_gamepad(_bad("1")),
            lambda: forget_gamepad(_bad(None)),
            lambda: forget_gamepad(_bad(0)),
            lambda: forget_gamepad(_bad(3)),
        )
    ),
    *(
        (
            "A `name` of `gamepad.start_remote` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: start_remote_gamepad(name=_bad(5)),
            lambda: start_remote_gamepad(name=_bad(b"x")),
            lambda: start_remote_gamepad(name="a" * 33),
            lambda: start_remote_gamepad(name="\ud800"),
        )
    ),
    *(
        (
            "A `player` of `gamepad.start_remote` that is no `int`",
            call,
            ValueError,
        )
        for call in (
            lambda: start_remote_gamepad(player=_bad(True)),
            lambda: start_remote_gamepad(player=_bad(1.0)),
            lambda: start_remote_gamepad(player=_bad("1")),
            lambda: start_remote_gamepad(player=_bad(0)),
            lambda: start_remote_gamepad(player=_bad(3)),
        )
    ),
    *(
        (
            "A `session` of `gamepad.stop_remote` that is no `int`",
            call,
            ValueError,
        )
        for call in (
            lambda: stop_remote_gamepad(_bad(True)),
            lambda: stop_remote_gamepad(_bad(1.0)),
            lambda: stop_remote_gamepad(_bad("7")),
            lambda: stop_remote_gamepad(_bad(None)),
            lambda: stop_remote_gamepad(_bad(0)),
            lambda: stop_remote_gamepad(_bad(-1)),
            lambda: stop_remote_gamepad(_bad(2**32)),
        )
    ),
    *(
        (
            "A `buttons`, `dpad`, `lx`, `ly`, `rx`, `ry`, `lt` or `rt` of `GamepadControls`",
            call,
            ValueError,
        )
        for call in (
            lambda: GamepadControls(buttons=_bad(True)),
            lambda: GamepadControls(buttons=_bad("START")),
            lambda: GamepadControls(buttons=_bad(["NOPE"])),
            lambda: GamepadControls(buttons=_bad(1 << 2)),
            lambda: GamepadControls(dpad=_bad(True)),
            lambda: GamepadControls(dpad=_bad(8)),
            lambda: GamepadControls(lx=_bad(1.0)),
            lambda: GamepadControls(ry=_bad(256)),
            lambda: GamepadControls(lt=_bad("1")),
            lambda: GamepadControls(rt=_bad(-1)),
        )
    ),
    *(
        (
            "A `token`, `sequence` or `controls` of `encode_controls`",
            call,
            ValueError,
        )
        for call in (
            lambda: encode_controls(_bad("00"), 1, GamepadControls()),
            lambda: encode_controls(_bad(None), 1, GamepadControls()),
            lambda: encode_controls(bytes(16), _bad(True), GamepadControls()),
            lambda: encode_controls(bytes(16), _bad(-1), GamepadControls()),
            lambda: encode_controls(bytes(16), _bad(2**32), GamepadControls()),
            lambda: encode_controls(bytes(16), 1, _bad(None)),
        )
    ),
    *(
        (
            "A `host` of `GamepadSender` and `AsyncGamepadSender` that is no `str`",
            call,
            ValueError,
        )
        for call in (
            lambda: GamepadSender(_bad(None), 4214, bytes(16)),
            lambda: GamepadSender(_bad(b"127.0.0.1"), 4214, bytes(16)),
            lambda: GamepadSender("", 4214, bytes(16)),
            lambda: AsyncGamepadSender(_bad(5), 4214, bytes(16)),
            lambda: AsyncGamepadSender("", 4214, bytes(16)),
        )
    ),
    *(
        (
            "A `port` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender`",
            call,
            ValueError,
        )
        for call in (
            lambda: _check_remote_port(_bad(True)),
            lambda: _check_remote_port(_bad(1.0)),
            lambda: _check_remote_port(_bad("4214")),
            lambda: _check_remote_port(0),
            lambda: _check_remote_port(65536),
            lambda: GamepadSender("127.0.0.1", _bad(True), bytes(16)),
            lambda: GamepadSender("127.0.0.1", _bad("4214"), bytes(16)),
            lambda: GamepadSender("127.0.0.1", 0, bytes(16)),
            lambda: AsyncGamepadSender("127.0.0.1", _bad(4214.0), bytes(16)),
            lambda: AsyncGamepadSender("127.0.0.1", 65536, bytes(16)),
        )
    ),
    *(
        (
            "A `keepalive` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender`",
            call,
            ValueError,
        )
        for call in (
            lambda: _check_keepalive(_bad(1)),
            lambda: _check_keepalive(_bad("yes")),
            lambda: _check_keepalive(_bad(None)),
            lambda: GamepadSender("127.0.0.1", 4214, bytes(16), keepalive=_bad(1)),
            lambda: AsyncGamepadSender(
                "127.0.0.1", 4214, bytes(16), keepalive=_bad("yes")
            ),
        )
    ),
    *(
        (
            "An `interval` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender`",
            call,
            ValueError,
        )
        for call in (
            lambda: _check_interval(_bad(True)),
            lambda: _check_interval(_bad("0.05")),
            lambda: _check_interval(0.004),
            lambda: _check_interval(0.2),
            lambda: _check_interval(math.nan),
            lambda: GamepadSender("127.0.0.1", 4214, bytes(16), interval=_bad(None)),
            lambda: AsyncGamepadSender("127.0.0.1", 4214, bytes(16), interval=0),
        )
    ),
    # MQTT TLS.
    *(
        (
            "A `pem` of `mqtt_tls.set_ca` that is no `str`, or holds a lone surrogate",
            call,
            ValueError,
        )
        for call in (
            lambda: set_mqtt_tls_ca(_bad(None)),
            lambda: set_mqtt_tls_ca(_bad(b"-----BEGIN CERTIFICATE-----")),
            lambda: set_mqtt_tls_ca(_bad(5)),
            lambda: set_mqtt_tls_ca(_CA + "\ud800"),
        )
    ),
    *(
        (
            "A `pem` of `mqtt_tls.set_ca` that is empty or only white space",
            call,
            ValueError,
        )
        for call in (
            lambda: set_mqtt_tls_ca(""),
            lambda: set_mqtt_tls_ca("  \n\t "),
        )
    ),
    (
        "A `pem` of `mqtt_tls.set_ca` of more than 65536 bytes in UTF-8",
        lambda: set_mqtt_tls_ca(_CA + "\n" * (65537 - len(_CA))),
        ValueError,
    ),
    *(
        (
            "A `pem` of `mqtt_tls.set_ca` that holds the text `PRIVATE KEY`, in upper, lower or mixed case",
            call,
            ValueError,
        )
        for call in (
            lambda: set_mqtt_tls_ca(_CA + "-----BEGIN PRIVATE KEY-----\nAAAA\n"),
            lambda: set_mqtt_tls_ca("-----BEGIN EC PRIVATE KEY-----\nAAAA\n" + _CA),
            lambda: set_mqtt_tls_ca(_CA + "-----BEGIN private key-----\nAAAA\n"),
            lambda: set_mqtt_tls_ca("-----BEGIN Private Key-----\nAAAA\n" + _CA),
        )
    ),
    *(
        (
            "A `pem` of `mqtt_tls.set_ca` without a block of a certificate",
            call,
            ValueError,
        )
        for call in (
            lambda: set_mqtt_tls_ca("hello"),
            lambda: set_mqtt_tls_ca(_CA.replace("\n", "")),
            lambda: set_mqtt_tls_ca(_CA.replace("\n", " ")),
            lambda: set_mqtt_tls_ca(_CA.replace("CERTIFICATE", "TRUSTED CERTIFICATE")),
            lambda: set_mqtt_tls_ca(
                "-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----\n"
            ),
            lambda: set_mqtt_tls_ca(
                "-----BEGIN CERTIFICATE-----\n\n\n-----END CERTIFICATE-----\n"
            ),
            lambda: set_mqtt_tls_ca("x" + _CA),
            lambda: set_mqtt_tls_ca(_CA.replace("-----END", "x-----END")),
            lambda: set_mqtt_tls_ca(_CA.replace("-----END C", "-----END X509 C")),
        )
    ),
    # Voice assistant.
    *(
        (
            "An `update` of `voice.update` that is no `VoiceUpdate`",
            call,
            ValueError,
        )
        for call in (
            lambda: update_voice(_bad(None)),
            lambda: update_voice(_bad({"wake_word": True})),
            lambda: update_voice(VoiceUpdate()),
        )
    ),
    *(
        (
            "An `assistant` of a `VoiceUpdate` that is not `off`, `ha` or `app:`",
            call,
            ValidationError,
        )
        for call in (
            lambda: VoiceUpdate(assistant=""),
            lambda: VoiceUpdate(assistant="on"),
            lambda: VoiceUpdate(assistant="app:"),
            lambda: VoiceUpdate(assistant="app:" + "a" * 33),
            lambda: VoiceUpdate(assistant="app:a b"),
            lambda: VoiceUpdate(assistant="app:active"),
            lambda: VoiceUpdate(assistant="app:next"),
            lambda: VoiceUpdate(assistant="app:previous"),
            lambda: VoiceUpdate(assistant="app:order"),
        )
    ),
    *(
        (
            "A `wake_sensitivity` of a `VoiceUpdate` that is not `low`, `normal` or `high`",
            call,
            ValidationError,
        )
        for call in (
            lambda: VoiceUpdate(wake_sensitivity=_bad("Low")),
            lambda: VoiceUpdate(wake_sensitivity=_bad("loud")),
            lambda: VoiceUpdate(wake_cutoff=0.29),
            lambda: VoiceUpdate(wake_cutoff=0.991),
            lambda: VoiceUpdate(wake_cutoff=math.nan),
            lambda: VoiceUpdate(wake_cutoff=math.inf),
        )
    ),
    *(
        (
            "A `url` of more than 512 characters, a `pipeline` of more than 128",
            call,
            ValidationError,
        )
        for call in (
            lambda: VoiceUpdate(url="a" * 513),
            lambda: VoiceUpdate(url="a b"),
            lambda: VoiceUpdate(url="a\\b"),
            lambda: VoiceUpdate(pipeline="a" * 129),
            lambda: VoiceUpdate(pipeline="\u00e4"),
            lambda: VoiceUpdate(device="a" * 65),
            lambda: VoiceUpdate(device="a-b"),
            lambda: VoiceUpdate(token="a b"),
        )
    ),
    *(
        (
            "A `token` of a `VoiceUpdate` that is empty",
            call,
            ValidationError,
        )
        for call in (
            lambda: VoiceUpdate(token=""),
            lambda: VoiceUpdate(token="a" * 4097),
            lambda: VoiceUpdate(token="a", clear_token=True),
        )
    ),
    (
        "A `voice.update` whose body has more than 8192 bytes",
        _voice_too_large,
        PayloadTooLargeError,
    ),
    (
        "`voice.update` or `voice.start` with a client that was made without `allow_web_ui_routes=True`",
        _voice_without_the_option,
        WebUiRoutesDisabledError,
    ),
    (
        "`voice.update` or `voice.start` with a client that was made without `allow_web_ui_routes=True`",
        _voice_start_without_the_option,
        WebUiRoutesDisabledError,
    ),
    # Size.
    ("A request body of more than 2 MiB", _too_large, PayloadTooLargeError),
]


def test_the_first_character_above_the_refused_ones_is_not_refused() -> None:
    # U+001F is a control character, and U+0020 is a space.
    replace_stations([RadioStation(name=" ", url="http://a.invalid/ x")])


def _section() -> str:
    start = _README.index(_SECTION)
    return _README[start : _README.index("\n### ", start + 1)]


def _rows(section: str) -> list[list[str]]:
    """Return the cells of the rows of the table that are no group heading."""
    lines = [line for line in section.splitlines() if line.startswith("| ")]
    cells = [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines]
    return [row for row in cells[2:] if not row[0].startswith("**")]


@pytest.mark.parametrize(("phrase", "call", "error"), _CASES)
def test_a_refusal_of_the_readme_is_raised(
    phrase: str, call: Callable[[], object], error: type[Exception]
) -> None:
    assert phrase in _section()

    with pytest.raises(error):
        call()


def test_every_row_of_the_table_has_a_refusal() -> None:
    rows = _rows(_section())

    assert len(rows) > 20
    for row in rows:
        assert any(phrase in row[0] for phrase, _, _ in _CASES), row[0][:60]


def test_the_error_column_names_the_errors_of_the_cases() -> None:
    for row in _rows(_section()):
        raised = {error.__name__ for phrase, _, error in _CASES if phrase in row[0]}
        assert set(re.findall(r"`(\w+)`", row[1])) == raised, row[0][:60]


# What the column of reasons names: a firmware, or this library.
_SOURCES = ("awtrix-linux", "upstream", "A choice of this library")


def test_the_reason_of_every_row_names_its_source() -> None:
    for row in _rows(_section()):
        assert any(source in row[2] for source in _SOURCES), row[0][:60]


def _prose(text: str) -> str:
    """Return a markdown text without its fenced code blocks."""
    return re.sub(r"^```.*?^```", "", text, flags=re.DOTALL | re.MULTILINE)


def _targets(text: str) -> list[str]:
    """Return the targets of the inline and the reference links of a text."""
    prose = _prose(text)
    return [
        *re.findall(r"\]\(([^)\s]+)", prose),
        *re.findall(r"^\[[^\]]+\]:\s*(\S+)", prose, flags=re.MULTILINE),
    ]


def test_no_link_of_the_readme_is_relative() -> None:
    targets = _targets(_README)

    assert targets
    assert [t for t in targets if not t.startswith("https://")] == []


def test_links_of_the_readme_point_at_this_repository_or_the_web() -> None:
    repository = "https://github.com/harrtho/awtrixng/blob/main/"
    for target in _targets(_README):
        if target.startswith(repository):
            assert (_ROOT / target.removeprefix(repository)).exists(), target


@pytest.mark.parametrize(
    "page", sorted((_ROOT / "docs").glob("*.md")), ids=lambda p: p.name
)
def test_relative_links_of_a_doc_page_exist(page: Path) -> None:
    for target in _targets(page.read_text(encoding="utf-8")):
        if not target.startswith(("https://", "http://", "#", "mailto:")):
            assert (page.parent / target.split("#")[0]).exists(), target


# Names in backticks that are no part of the package. ValidationError is the
# error of pydantic.
_FOREIGN = {
    "Battery",
    "Date",
    "Humidity",
    "Status",
    "Temperature",
    "Time",
    "Operation",
    "ValidationError",
    "SecretStr",
}
_RESOURCES = {
    "activation": ActivationResource,
    "apps": AppsResource,
    "audio": AudioResource,
    "audio.stations": AudioStationsResource,
    "audio.melodies": AudioMelodiesResource,
    "audio.mp3": AudioMp3Resource,
    "scripts.sounds": ScriptSoundsResource,
    "device": DeviceResource,
    "display": DisplayResource,
    "files": FilesResource,
    "gamepad": GamepadResource,
    "script_host": ScriptHostResource,
    "icons": IconsResource,
    "indicators": IndicatorsResource,
    "maintenance": MaintenanceResource,
    "mqtt_tls": MqttTlsResource,
    "notifications": NotificationsResource,
    "oauth": OAuthResource,
    "secrets": SecretsResource,
    "settings": SettingsResource,
    "speech": SpeechResource,
    "voice": VoiceResource,
}


def _names() -> set[str]:
    return set(re.findall(r"`([A-Za-z_][A-Za-z0-9_.]*)(?:\(\))?`", _prose(_README)))


def test_the_readme_names_only_public_classes() -> None:
    named = {
        name
        for name in _names()
        if re.fullmatch(r"[A-Z][a-z][A-Za-z0-9]*", name) and "." not in name
    }

    unknown = {
        name
        for name in named - _FOREIGN
        if name not in awtrixng.__all__ and not hasattr(builtins, name)
    }
    assert unknown == set()


def test_the_readme_names_only_methods_that_exist() -> None:
    for name in _names():
        resource, _, resource_method = name.rpartition(".")
        if resource in _RESOURCES:
            # A group inside a group, such as audio.stations.get.
            assert hasattr(_RESOURCES[resource], resource_method), name
            continue
        owner, _, method = name.partition(".")
        if owner in _RESOURCES:
            # A bare name such as `files` is the field of an answer, not a call.
            assert not method or hasattr(_RESOURCES[owner], method), name
        elif owner in awtrixng.__all__ and method:
            assert hasattr(getattr(awtrixng, owner), method), name


_PAYLOAD_DOC = (_ROOT / "docs" / "payload.md").read_text(encoding="utf-8")


def _backticked(text: str) -> set[str]:
    return set(re.findall(r"`([^`]+)`", text))


def _fields(*models: type[BaseModel]) -> list[tuple[str, str]]:
    """Return the Python name and the wire name of each field of the models."""
    return [
        (name, field.alias or name)
        for model in models
        for name, field in model.model_fields.items()
    ]


@pytest.mark.parametrize(
    ("name", "alias"), _fields(Payload, Notification, PushedApp, Scroll)
)
def test_every_field_is_in_the_payload_doc(name: str, alias: str) -> None:
    documented = _backticked(_PAYLOAD_DOC)

    assert alias in documented
    assert name in documented or name == alias


def _draw_commands() -> list[type[DrawCommand]]:
    return [
        value
        for name in awtrixng.__all__
        if isinstance(value := getattr(awtrixng, name), type)
        and issubclass(value, DrawCommand)
        and value is not DrawCommand
    ]


def test_there_are_draw_commands() -> None:
    assert len(_draw_commands()) == 9


@pytest.mark.parametrize("command", _draw_commands(), ids=lambda c: c.__name__)
def test_every_draw_command_is_in_the_payload_doc(command: type[DrawCommand]) -> None:
    documented = _backticked(_PAYLOAD_DOC)

    assert command.__name__ in documented
    assert command._NAME in documented


def _python_blocks(text: str) -> list[str]:
    """Return the fenced blocks of Python code of a markdown text."""
    return re.findall(r"^```python\n(.*?)^```", text, flags=re.DOTALL | re.MULTILINE)


_PYTHON_BLOCKS = _python_blocks(_README)


def test_the_readme_has_python_blocks() -> None:
    assert _PYTHON_BLOCKS


@pytest.mark.parametrize("block", _PYTHON_BLOCKS)
def test_every_python_block_of_the_readme_parses(block: str) -> None:
    ast.parse(block)


def _called_names(block: str) -> list[tuple[list[str], int, list[str]]]:
    """Return the calls on ``clock``: the attribute chain, the number of arguments
    by position and the names of the arguments by keyword."""
    calls: list[tuple[list[str], int, list[str]]] = []
    for node in ast.walk(ast.parse(block)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        names: list[str] = []
        target: ast.expr = node.func
        while isinstance(target, ast.Attribute):
            names.append(target.attr)
            target = target.value
        if isinstance(target, ast.Name) and target.id == "clock":
            keywords = [k.arg for k in node.keywords if k.arg is not None]
            calls.append((names[::-1], len(node.args), keywords))
    return calls


def _clock_calls() -> list[tuple[str, int, tuple[str, ...]]]:
    return sorted(
        {
            (".".join(chain), count, tuple(keywords))
            for block in _PYTHON_BLOCKS
            for chain, count, keywords in _called_names(block)
        }
    )


@pytest.mark.parametrize(("path", "count", "keywords"), _clock_calls())
def test_a_call_on_the_clock_in_the_readme_exists_and_takes_its_arguments(
    path: str, count: int, keywords: tuple[str, ...]
) -> None:
    with AwtrixClient("clock.invalid") as clock:
        target: Any = clock
        for name in path.split("."):
            assert hasattr(target, name), path
            target = getattr(target, name)

        inspect.signature(target).bind(*[None] * count, **dict.fromkeys(keywords))


_DISCOVERY_FUNCTIONS: dict[str, Callable[..., object]] = {
    "discover": discover,
    "discover_async": discover_async,
    "discover_mdns": discover_mdns,
    "discover_mdns_async": discover_mdns_async,
}


def _discovery_calls() -> list[tuple[str, int, tuple[str, ...]]]:
    calls: set[tuple[str, int, tuple[str, ...]]] = set()
    for block in _PYTHON_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in _DISCOVERY_FUNCTIONS
            ):
                keywords = tuple(k.arg for k in node.keywords if k.arg is not None)
                calls.add((node.func.id, len(node.args), keywords))
    return sorted(calls)


@pytest.mark.parametrize(("name", "count", "keywords"), _discovery_calls())
def test_a_discovery_call_in_the_readme_takes_its_arguments(
    name: str, count: int, keywords: tuple[str, ...]
) -> None:
    # Only the signature is bound: nothing is called.
    inspect.signature(_DISCOVERY_FUNCTIONS[name]).bind(
        *[None] * count, **dict.fromkeys(keywords)
    )


def test_the_discovery_calls_of_the_readme_include_both_kinds() -> None:
    names = {name for name, _, _ in _discovery_calls()}

    assert names == set(_DISCOVERY_FUNCTIONS)


def test_a_found_clock_in_the_readme_has_the_fields_that_it_reads() -> None:
    fields = {field.name for field in dataclasses.fields(awtrixng.DiscoveredClock)}
    read: set[str] = set()
    for block in _PYTHON_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "found"
            ):
                read.add(node.attr)

    assert {"hostname", "address", "port", "id"} <= read
    assert read <= fields


def test_the_scripts_calls_of_the_readme_are_among_those_checked() -> None:
    paths = {path for path, _, _ in _clock_calls()}

    assert {
        "scripts.install",
        "scripts.source",
        "scripts.update",
        "scripts.config",
        "scripts.update_config",
        "scripts.data",
        "scripts.update_data",
        "scripts.shared",
        "scripts.sounds.list",
        "scripts.sounds.upload",
        "scripts.sounds.delete",
        "scripts.sounds.delete_all",
        "scripts.remove",
    } <= paths


_GUIDES = ("system", "maintenance", "discovery", "layouts")
_GUIDE_BLOCKS = [
    (name, block)
    for name in _GUIDES
    if (_ROOT / "docs" / f"{name}.md").exists()
    for block in _python_blocks((_ROOT / "docs" / f"{name}.md").read_text("utf-8"))
]


def test_the_guides_have_python_blocks() -> None:
    assert {name for name, _ in _GUIDE_BLOCKS} == set(_GUIDES)


@pytest.mark.parametrize("block", [block for _, block in _GUIDE_BLOCKS])
def test_every_python_block_of_a_guide_parses(block: str) -> None:
    ast.parse(block)


def _guide_clock_calls() -> list[tuple[str, int, tuple[str, ...]]]:
    return sorted(
        {
            (".".join(chain), count, tuple(keywords))
            for _, block in _GUIDE_BLOCKS
            for chain, count, keywords in _called_names(block)
        }
    )


@pytest.mark.parametrize(("path", "count", "keywords"), _guide_clock_calls())
def test_a_call_on_the_clock_in_a_guide_exists_and_takes_its_arguments(
    path: str, count: int, keywords: tuple[str, ...]
) -> None:
    with AwtrixClient("clock.invalid") as clock:
        target: Any = clock
        for name in path.split("."):
            assert hasattr(target, name), path
            target = getattr(target, name)

        inspect.signature(target).bind(*[None] * count, **dict.fromkeys(keywords))


def _guide_discovery_calls() -> list[tuple[str, int, tuple[str, ...]]]:
    calls: set[tuple[str, int, tuple[str, ...]]] = set()
    for _, block in _GUIDE_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in _DISCOVERY_FUNCTIONS
            ):
                keywords = tuple(k.arg for k in node.keywords if k.arg is not None)
                calls.add((node.func.id, len(node.args), keywords))
    return sorted(calls)


@pytest.mark.parametrize(("name", "count", "keywords"), _guide_discovery_calls())
def test_a_discovery_call_in_a_guide_takes_its_arguments(
    name: str, count: int, keywords: tuple[str, ...]
) -> None:
    # Only the signature is bound: nothing is called, and nothing reaches a network.
    inspect.signature(_DISCOVERY_FUNCTIONS[name]).bind(
        *[None] * count, **dict.fromkeys(keywords)
    )


def test_the_discovery_guide_shows_both_kinds_of_discovery() -> None:
    names = {name for name, _, _ in _guide_discovery_calls()}

    assert names == set(_DISCOVERY_FUNCTIONS)


def test_a_found_clock_in_a_guide_has_the_fields_that_it_reads() -> None:
    fields = {field.name for field in dataclasses.fields(awtrixng.DiscoveredClock)}
    read: set[str] = set()
    for _, block in _GUIDE_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "found"
            ):
                read.add(node.attr)

    assert read
    assert read <= fields


def test_the_guides_import_only_names_that_exist() -> None:
    for _, block in _GUIDE_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if isinstance(node, ast.ImportFrom) and node.module:
                module = __import__(node.module, fromlist=["*"])
                for alias in node.names:
                    assert hasattr(module, alias.name), alias.name


def test_the_manual_checks_hold_no_code_that_talks_to_a_clock() -> None:
    text = (_ROOT / "docs" / "manual-checks.md").read_text(encoding="utf-8")
    code = "\n".join(_python_blocks(text))

    assert not re.search(r"AwtrixClient|discover|import awtrixng|clock\.", code)


@pytest.mark.parametrize("name", [*_GUIDES, "manual-checks"])
def test_the_new_pages_exist_and_the_readme_links_them(name: str) -> None:
    assert (_ROOT / "docs" / f"{name}.md").is_file()
    assert f"/blob/main/docs/{name}.md" in _README


# The variables of the examples of the guides and the classes that they hold.
_RESULTS: dict[str, tuple[type, ...]] = {
    "config": (awtrixng.SystemConfig,),
    "network": (awtrixng.WifiNetwork,),
    "page": (awtrixng.LogPage,),
    "result": (awtrixng.RestoreResult, awtrixng.FirmwareUpdateResult),
    "found": (awtrixng.DiscoveredClock,),
}


def _has_attribute(cls: type, name: str) -> bool:
    fields = getattr(cls, "model_fields", None) or {}
    if dataclasses.is_dataclass(cls):
        return name in {field.name for field in dataclasses.fields(cls)}
    return name in fields or hasattr(cls, name)


def test_a_result_read_in_a_guide_has_the_attribute_that_it_reads() -> None:
    read: set[tuple[str, str]] = set()
    for _, block in _GUIDE_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in _RESULTS
            ):
                read.add((node.value.id, node.attr))

    assert read
    for variable, attribute in read:
        assert any(_has_attribute(c, attribute) for c in _RESULTS[variable]), (
            variable,
            attribute,
        )


# The models whose keyword arguments the guides use, by the name of the class.
_GUIDE_MODELS: dict[str, type[BaseModel]] = {
    "SystemUpdate": awtrixng.SystemUpdate,
    "Layout": awtrixng.Layout,
    "LayoutRegion": awtrixng.LayoutRegion,
    "LayoutChart": awtrixng.LayoutChart,
    "LayoutBox": awtrixng.LayoutBox,
    "PushedApp": awtrixng.PushedApp,
    "Notification": awtrixng.Notification,
}


def test_a_constructor_call_in_a_guide_takes_its_arguments() -> None:
    seen: set[str] = set()
    for _, block in _GUIDE_BLOCKS:
        for node in ast.walk(ast.parse(block)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            keywords = {k.arg: None for k in node.keywords if k.arg}
            if node.func.id == "AwtrixClient":
                inspect.signature(AwtrixClient).bind(
                    *[None] * len(node.args), **keywords
                )
            elif node.func.id in _GUIDE_MODELS:
                model = _GUIDE_MODELS[node.func.id]
                assert set(keywords) <= set(model.model_fields), node.func.id
            else:
                continue
            seen.add(node.func.id)

    assert seen == {"AwtrixClient", *_GUIDE_MODELS}


def _slug(heading: str) -> str:
    """Return the anchor that GitHub makes of a heading."""
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def _anchors(text: str) -> set[str]:
    return {
        _slug(m) for m in re.findall(r"^#{1,6} (.+)$", _prose(text), flags=re.MULTILINE)
    }


@pytest.mark.parametrize(
    "page", sorted((_ROOT / "docs").glob("*.md")), ids=lambda p: p.name
)
def test_the_anchors_of_a_doc_page_exist(page: Path) -> None:
    for target in _targets(page.read_text(encoding="utf-8")):
        if target.startswith(("https://", "http://", "mailto:")):
            continue
        path, _, anchor = target.partition("#")
        if anchor:
            linked = page if not path else page.parent / path
            assert anchor in _anchors(linked.read_text("utf-8")), target
