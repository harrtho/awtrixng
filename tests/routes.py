"""Every route that the library uses, written by hand.

A new route belongs into this table, which ``tests/test_routes.py`` compares
with the request builders and with section 4 of the feature specification, whose
feature IDs, methods and paths it uses.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

from awtrixng._requests.activation import get_activation, set_activation
from awtrixng._requests.apps import (
    delete_app,
    get_builtin_config,
    list_apps,
    next_app,
    previous_app,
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
    get_audio_state,
    get_stations,
    list_melodies,
    list_mp3s,
    play_clip,
    play_sound,
    rename_mp3,
    replace_stations,
    save_melody,
    stop_audio,
    upload_mp3,
)
from awtrixng._requests.base import Operation
from awtrixng._requests.capabilities import get_capabilities
from awtrixng._requests.device import (
    get_plain_version,
    get_state,
    get_version,
    reboot_device,
    sleep_device,
)
from awtrixng._requests.display import (
    delete_moodlight,
    get_display,
    get_screen,
    update_moodlight,
    update_overlay,
    update_power,
)
from awtrixng._requests.files import delete_file, download_file, list_files, upload_file
from awtrixng._requests.firmware import update_firmware
from awtrixng._requests.gamepad import (
    forget_gamepad,
    get_gamepad,
    pair_gamepad,
    start_remote_gamepad,
    stop_remote_gamepad,
)
from awtrixng._requests.icons import (
    delete_icon_origin,
    list_icon_origins,
    rename_icon,
    set_icon_origin,
)
from awtrixng._requests.indicators import clear_indicator, set_indicator
from awtrixng._requests.logs import get_logs
from awtrixng._requests.maintenance import factory_reset_device, restore_backup
from awtrixng._requests.mqtt_tls import (
    delete_mqtt_tls_ca,
    get_mqtt_tls,
    set_mqtt_tls_ca,
)
from awtrixng._requests.notifications import dismiss_notification, send_notification
from awtrixng._requests.oauth import (
    finish_sign_in,
    get_sign_in,
    list_sign_ins,
    set_client,
    sign_out,
    start_sign_in,
)
from awtrixng._requests.script_host import act_script_host, get_script_host
from awtrixng._requests.scripts import (
    delete_script_sound,
    delete_script_sounds,
    get_script_config,
    get_script_data,
    get_script_source,
    get_shared_values,
    install_script,
    list_script_sounds,
    update_script,
    update_script_config,
    update_script_data,
    upload_script_sound,
)
from awtrixng._requests.secrets import (
    delete_secret,
    get_secret_keys,
    list_secret_apps,
    set_secrets,
)
from awtrixng._requests.settings import get_settings, reset_settings, update_settings
from awtrixng._requests.speech import (
    delete_speech_voice,
    get_speech_voice,
    upload_speech_voice,
)
from awtrixng._requests.system import get_system, get_wifi_scan, update_system
from awtrixng._requests.voice import get_voice, start_voice, update_voice
from awtrixng.models.audio import RadioStation
from awtrixng.models.notification import Notification
from awtrixng.models.pushed_app import PushedApp
from awtrixng.models.settings_update import SettingsUpdate
from awtrixng.models.system import SystemUpdate
from awtrixng.models.voice import VoiceUpdate
from tests.pems import CA


@dataclass(frozen=True)
class Route:
    """A route and the builder of its requests."""

    feature: str
    method: str
    # A name in braces stands for one segment of the path, and "*" for one or more.
    path: str
    builder: Callable[..., Operation[object]]
    # What the builder is called with.
    arguments: Mapping[str, object] = field(default_factory=dict)


ROUTES: Final = (
    Route("F01", "GET", "/api/v1/device", get_state),
    Route("F02", "GET", "/api/v1/version", get_version),
    Route("F03", "GET", "/version", get_plain_version),
    Route("F04", "GET", "/api/v1/capabilities", get_capabilities),
    Route("F05", "POST", "/api/v1/device/reboot", reboot_device),
    Route(
        "F06",
        "POST",
        "/api/v1/device/sleep",
        sleep_device,
        {"duration": 1000},
    ),
    # By the upstream description, this erases the settings, the Wi-Fi details and all
    # files of the clock. The hardware transport refuses it with every option.
    Route(
        "F07",
        "POST",
        "/api/v1/device/factory-reset",
        factory_reset_device,
        {"confirm": True},
    ),
    # The lines can hold private data. The hardware transport never reads the log.
    Route("F08", "GET", "/api/v1/logs", get_logs),
    Route("F09", "GET", "/api/v1/display", get_display),
    Route("F10", "PATCH", "/api/v1/display", update_power, {"power": True}),
    Route("F10", "PATCH", "/api/v1/display", update_overlay, {"overlay": None}),
    Route(
        "F11",
        "PUT",
        "/api/v1/display/moodlight",
        update_moodlight,
        {"brightness": 70},
    ),
    Route("F12", "DELETE", "/api/v1/display/moodlight", delete_moodlight),
    Route("F13", "GET", "/api/v1/display/screen", get_screen),
    Route(
        "F14",
        "PUT",
        "/api/v1/indicators/{id}",
        set_indicator,
        {"indicator": 1, "blink_ms": 0},
    ),
    Route(
        "F15", "DELETE", "/api/v1/indicators/{id}", clear_indicator, {"indicator": 1}
    ),
    Route(
        "F16",
        "POST",
        "/api/v1/notifications",
        send_notification,
        {"notification": Notification(text="x")},
    ),
    Route("F17", "DELETE", "/api/v1/notifications/active", dismiss_notification),
    Route(
        "F18",
        "DELETE",
        "/api/v1/notifications/{name}",
        dismiss_notification,
        {"name": "x"},
    ),
    Route(
        "F19",
        "PUT",
        "/api/v1/apps/pushed/{name}",
        push_app,
        {"name": "x", "app": PushedApp(text="x")},
    ),
    Route(
        "F19",
        "PUT",
        "/api/v1/apps/pushed/{name}",
        push_apps,
        {"name": "x", "apps": [PushedApp(text="x")]},
    ),
    Route("F20", "DELETE", "/api/v1/apps/{name}", delete_app, {"name": "x"}),
    Route("F21", "GET", "/api/v1/apps", list_apps),
    Route("F22", "PUT", "/api/v1/apps/active", show_app, {"name": "x"}),
    Route("F23", "POST", "/api/v1/apps/next", next_app),
    Route("F24", "POST", "/api/v1/apps/previous", previous_app),
    Route(
        "F25",
        "PUT",
        "/api/v1/apps/order",
        set_app_order,
        {"disabled": [], "order": ["x"]},
    ),
    Route(
        "F26",
        "PUT",
        "/api/v1/apps/{name}/enabled",
        set_app_enabled,
        {"name": "x", "enabled": True},
    ),
    Route(
        "F27",
        "GET",
        "/api/v1/apps/builtin/{name}/config",
        get_builtin_config,
        {"name": "x"},
    ),
    Route(
        "F28",
        "PATCH",
        "/api/v1/apps/builtin/{name}/config",
        update_builtin_config,
        {"name": "x", "changes": {"time24h": True}},
    ),
    Route("F29", "GET", "/api/v1/settings", get_settings),
    Route(
        "F30",
        "PATCH",
        "/api/v1/settings",
        update_settings,
        {"update": SettingsUpdate(brightness=1)},
    ),
    Route(
        "F31",
        "POST",
        "/api/v1/settings/reset",
        reset_settings,
        {"confirm": True},
    ),
    Route("F32", "GET", "/api/v1/audio", get_audio_state),
    Route("F33", "POST", "/api/v1/audio/play", play_sound, {"sound": "x"}),
    Route("F34", "POST", "/api/v1/audio/stop", stop_audio),
    Route("F35", "POST", "/api/v1/audio/clip", play_clip, {"data": b"x"}),
    Route("F36", "GET", "/api/v1/audio/melodies", list_melodies),
    Route(
        "F37",
        "PUT",
        "/api/v1/audio/melodies/{name}",
        save_melody,
        {"name": "x", "rtttl": "d=4,o=5,b=100:e"},
    ),
    Route(
        "F38", "DELETE", "/api/v1/audio/melodies/{name}", delete_melody, {"name": "x"}
    ),
    Route("F39", "GET", "/api/v1/audio/mp3", list_mp3s),
    Route("F40", "POST", "/api/v1/audio/mp3", upload_mp3, {"data": b"x", "name": "x"}),
    Route("F41", "DELETE", "/api/v1/audio/mp3/{name}", delete_mp3, {"name": "x"}),
    Route(
        "F42",
        "POST",
        "/api/v1/audio/mp3/rename",
        rename_mp3,
        {"old": "x", "new": "y"},
    ),
    Route("F43", "GET", "/api/v1/audio/stations", get_stations),
    Route(
        "F44",
        "PUT",
        "/api/v1/audio/stations",
        replace_stations,
        {"stations": [RadioStation(name="x", url="http://x.invalid/")]},
    ),
    Route("F45", "GET", "/api/v1/files", list_files),
    Route(
        "F46",
        "POST",
        "/api/v1/files",
        upload_file,
        {"data": b"x", "directory": "/ICONS", "filename": "x.gif"},
    ),
    Route("F47", "DELETE", "/api/v1/files", delete_file, {"path": "/ICONS/x.gif"}),
    Route("F48", "GET", "/ICONS/*", download_file, {"path": "/ICONS/a.gif"}),
    Route("F48", "GET", "/MELODIES/*", download_file, {"path": "/MELODIES/a.txt"}),
    Route("F48", "GET", "/PALETTES/*", download_file, {"path": "/PALETTES/a.txt"}),
    Route("F48", "GET", "/MP3/*", download_file, {"path": "/MP3/a.mp3"}),
    Route("F48", "GET", "/SCRIPTS/*", download_file, {"path": "/SCRIPTS/a.ax"}),
    Route("F48", "GET", "/apploop.json", download_file, {"path": "/apploop.json"}),
    Route("F48", "GET", "/radio.json", download_file, {"path": "/radio.json"}),
    Route(
        "F49",
        "POST",
        "/api/v1/icons/rename",
        rename_icon,
        {"old": "a.gif", "new": "b.gif"},
    ),
    Route("F50", "GET", "/api/v1/icons/origins", list_icon_origins),
    Route(
        "F51",
        "PUT",
        "/api/v1/icons/origins",
        set_icon_origin,
        {
            "name": "a.gif",
            "hub": "https://h.invalid/icons/",
            "slug": "a",
            "sha256": "0" * 64,
        },
    ),
    Route(
        "F52", "DELETE", "/api/v1/icons/origins", delete_icon_origin, {"name": "a.gif"}
    ),
    Route("F53", "GET", "/api/v1/apps/script/{name}", get_script_source, {"name": "a"}),
    Route(
        "F54",
        "PUT",
        "/api/v1/apps/script/{name}",
        install_script,
        {"name": "a", "source": "return nil"},
    ),
    Route(
        "F55",
        "PUT",
        "/api/v1/apps/script-update/{name}",
        update_script,
        {"name": "a", "source": "return nil", "expected_source": None},
    ),
    Route("F56", "GET", "/api/v1/apps/{name}/config", get_script_config, {"name": "a"}),
    Route(
        "F57",
        "PATCH",
        "/api/v1/apps/{name}/config",
        update_script_config,
        {"name": "a", "changes": {"who": "x"}},
    ),
    Route("F58", "GET", "/api/v1/apps/{name}/data", get_script_data, {"name": "a"}),
    Route(
        "F59",
        "PATCH",
        "/api/v1/apps/{name}/data",
        update_script_data,
        {"name": "a", "changes": {"k": 1}},
    ),
    Route(
        "F60",
        "GET",
        "/api/v1/apps/script/{name}/sounds",
        list_script_sounds,
        {"name": "a"},
    ),
    Route(
        "F61",
        "POST",
        "/api/v1/apps/script/{name}/sounds",
        upload_script_sound,
        {"name": "a", "data": b"ID3", "sound": "x"},
    ),
    Route(
        "F62",
        "DELETE",
        "/api/v1/apps/script/{name}/sounds/{sound}",
        delete_script_sound,
        {"name": "a", "sound": "x"},
    ),
    Route(
        "F63",
        "DELETE",
        "/api/v1/apps/script/{name}/sounds",
        delete_script_sounds,
        {"name": "a"},
    ),
    Route("F64", "GET", "/api/v1/scripts/shared", get_shared_values),
    Route("F65", "GET", "/api/v1/system", get_system, {"include_secrets": False}),
    Route(
        "F66",
        "PUT",
        "/api/v1/system",
        update_system,
        {"update": SystemUpdate(tz_name="Europe/Berlin")},
    ),
    Route("F67", "GET", "/api/v1/system/wifi-scan", get_wifi_scan),
    # By the upstream description, this installs a firmware and restarts the clock.
    # The hardware transport refuses it with every option.
    Route(
        "F68",
        "POST",
        "/update",
        update_firmware,
        {"data": b"x", "filename": "firmware-awtrix-ng.bin", "confirm": True},
    ),
    # By the upstream description, this overwrites the settings, the system
    # configuration and the files of the clock. The hardware transport refuses it with
    # every option.
    Route(
        "F69",
        "POST",
        "/api/v1/restore",
        restore_backup,
        {"data": b"PK", "filename": "backup.zip", "confirm": True},
    ),
    Route(
        "F70",
        "GET",
        "/api/v1/scripthost",
        get_script_host,
        {"include_secrets": False},
    ),
    # Acts for the scripts of the host, with the pairing key of a made-up value. The
    # hardware transport refuses it with every option.
    Route(
        "F71",
        "POST",
        "/api/v1/scripthost/act",
        act_script_host,
        {"key": "made-up-key-0001", "act": "next"},
    ),
    Route("F72", "GET", "/api/v1/gamepad", get_gamepad),
    Route("F73", "POST", "/api/v1/gamepad/pair", pair_gamepad),
    Route("F74", "DELETE", "/api/v1/gamepad/{id}", forget_gamepad, {"slot": 1}),
    Route("F75", "POST", "/api/v1/gamepad/remote", start_remote_gamepad),
    Route(
        "F76",
        "DELETE",
        "/api/v1/gamepad/remote/{session}",
        stop_remote_gamepad,
        {"session": 1},
    ),
    # The fingerprint of a refused broker identifies it. The hardware transport
    # never reads the state.
    Route("F77", "GET", "/api/v1/mqtt/tls", get_mqtt_tls),
    # F78 and F79 change whom the clock trusts for its MQTT broker, and the clock never
    # returns what was uploaded. The hardware transport refuses both with every option.
    Route("F78", "PUT", "/api/v1/mqtt/tls/ca", set_mqtt_tls_ca, {"pem": CA}),
    Route("F79", "DELETE", "/api/v1/mqtt/tls/ca", delete_mqtt_tls_ca),
    # The settings name a home and its services. The hardware transport never reads
    # the state.
    Route("F80", "GET", "/api/v1/voice", get_voice),
    # F81 changes the settings of the assistant and takes a token, and the clock
    # takes it only from the web UI. The hardware transport refuses it with every
    # option.
    Route(
        "F81",
        "POST",
        "/api/v1/voice",
        update_voice,
        {"update": VoiceUpdate(wake_word=True)},
    ),
    # F82 starts the assistant, which can open the microphone and play sound. The
    # hardware transport refuses it with every option.
    Route("F82", "POST", "/api/v1/voice/start", start_voice),
    # The hardware transport never reads the speech voice, and refuses every request
    # to a path that starts with /api/v1/speech.
    Route("F83", "GET", "/api/v1/speech/voice", get_speech_voice),
    # F84 uploads a voice pack, which replaces the one that is uploaded. The hardware
    # transport refuses it with every option.
    Route("F84", "POST", "/api/v1/speech/voice", upload_speech_voice, {"data": b"x"}),
    # F85 removes the voice pack that was uploaded. The hardware transport refuses it
    # with every option.
    Route("F85", "DELETE", "/api/v1/speech/voice", delete_speech_voice),
    # The hardware transport never reads the activation answer, and refuses every
    # request to a path that starts with /api/v1/activation.
    Route("F86", "GET", "/api/v1/activation", get_activation),
    # F87 answers the activation question. True makes the clock report once to a third
    # party, which cannot be taken back. The hardware transport refuses it with every
    # option.
    Route("F87", "PUT", "/api/v1/activation", set_activation, {"consent": True}),
    # The hardware transport never reads the sign-ins of the scripts, and refuses every
    # request to a path that starts with /api/v1/oauth.
    Route("F88", "GET", "/api/v1/oauth", list_sign_ins),
    # The hardware transport never reads the sign-in of one script, either.
    Route("F89", "GET", "/api/v1/oauth/{name}", get_sign_in, {"name": "x"}),
    # F90 saves the client ID and the client secret of a script. The hardware transport
    # refuses it with every option.
    Route(
        "F90",
        "POST",
        "/api/v1/oauth/{name}",
        set_client,
        {"name": "x", "client_id": "x"},
    ),
    # F91 starts a sign-in and returns the address of the provider. The hardware
    # transport refuses it with every option.
    Route("F91", "POST", "/api/v1/oauth/{name}/start", start_sign_in, {"name": "x"}),
    # F92 hands a code and a state to the clock, which sends the code to the provider.
    # The hardware transport refuses it with every option.
    Route(
        "F92",
        "POST",
        "/api/v1/oauth/{name}/code",
        finish_sign_in,
        {"name": "x", "code": "x", "state": "x"},
    ),
    # F93 signs a script out and clears its tokens. The hardware transport refuses it
    # with every option.
    Route("F93", "DELETE", "/api/v1/oauth/{name}", sign_out, {"name": "x"}),
    # The hardware transport never reads the names of the scripts with API keys, and
    # refuses every request to a path that starts with /api/v1/secrets.
    Route("F94", "GET", "/api/v1/secrets", list_secret_apps),
    # The hardware transport never reads the keys of one script, either.
    Route("F95", "GET", "/api/v1/secrets/{name}", get_secret_keys, {"name": "x"}),
    # F96 saves the values of API keys of a script. The hardware transport refuses it
    # with every option.
    Route(
        "F96",
        "PUT",
        "/api/v1/secrets/{name}",
        set_secrets,
        {"name": "x", "values": {"x": "x"}},
    ),
    # F97 erases the value of an API key of a script. The hardware transport refuses it
    # with every option.
    Route(
        "F97",
        "DELETE",
        "/api/v1/secrets/{name}/{key}",
        delete_secret,
        {"name": "x", "key": "x"},
    ),
)

# The builders of the routes that act like the web UI of the clock, with the header
# that marks each of them. A route that is not listed sends no such header.
WEB_UI_ROUTES: Final[Mapping[Callable[..., Operation[object]], str]] = {
    update_voice: "X-Awtrix-Voice",
    start_voice: "X-Awtrix-Voice",
    set_client: "X-Awtrix-OAuth",
    start_sign_in: "X-Awtrix-OAuth",
    finish_sign_in: "X-Awtrix-OAuth",
    sign_out: "X-Awtrix-OAuth",
    set_secrets: "X-Awtrix-Secret",
    delete_secret: "X-Awtrix-Secret",
}
