"""Answers of clocks that tests share.

The values are made up for the tests, apart from the names that the protocol
fixes, such as those of platforms and states.
"""

from typing import Any

# An ESP32 with a light sensor, a battery and a climate sensor, whose MQTT
# connection is down.
ESP32_STATE: dict[str, Any] = {
    "batteryPercent": 61,
    "batteryPinMillivolts": 2162,
    "batteryVoltage": 3.87,
    "boardType": "awtrixng",
    "brightness": 77,
    "currentApp": "Date",
    "fps": 39,
    "freeHeapBytes": 101000,
    "hostname": "clock-hall",
    "humidity": 55.5,
    "indicators": [
        {"blinkMs": 250, "color": "#10A0F0", "fadeMs": 0, "on": True},
        {"blinkMs": 0, "color": "#203040", "fadeMs": 0, "on": False},
        {"blinkMs": 0, "color": "#050607", "fadeMs": 900, "on": False},
    ],
    "ipAddress": "198.51.100.7",
    "largestFreeBlockBytes": 51000,
    "ldrRaw": 512,
    "lightLevel": 12.5,
    "lowBattery": True,
    "macAddress": "00:00:DE:AD:BE:EF",
    "matrixPower": False,
    "messageCount": 14,
    "minFreeHeapBytes": 80500,
    "mirror": {"sharing": True, "source": "", "state": "off", "viewers": 1},
    "mqtt": {
        "attempts": 3,
        "connects": 0,
        "enabled": True,
        "endpoint": "",
        "error": "refused",
        "host": "broker.invalid",
        "lastError": "refused",
        "retryInMs": 18000,
        "state": "offline",
    },
    "pressureHpa": 998.4,
    "resetReason": "poweron",
    "scriptHeapBudgetBytes": 90000,
    "scriptHeapPool": "internal",
    "scriptingRunning": False,
    "soc": "esp32",
    "temperature": 19,
    "uid": "0000deadbeef",
    "updateImage": "firmware-awtrix-ng.bin",
    "uptimeSeconds": 90061,
    "version": "1.3.0",
    "wifi": {
        "attempts": 0,
        "connects": 2,
        "enabled": True,
        "endpoint": "198.51.100.7",
        "error": None,
        "host": "example-network",
        "lastError": "lost",
        "retryInMs": 0,
        "state": "connected",
    },
    "wifiRssi": -67,
}

# A TC002, which mirrors another clock and reports updates.
TC002_STATE: dict[str, Any] = {
    "batteryPercent": 93,
    "batteryVoltage": 4.07,
    "boardType": "tc002",
    "brightness": 187,
    "currentApp": "",
    "fps": 58,
    "freeHeapBytes": 40000000,
    "hostname": "clock-desk",
    "indicators": [
        {"blinkMs": 0, "color": "#AA0011", "fadeMs": 300, "on": True},
        {"blinkMs": 150, "color": "#00BB22", "fadeMs": 0, "on": True},
        {"blinkMs": 0, "color": "#3300CC", "fadeMs": 0, "on": False},
    ],
    "ipAddress": "198.51.100.8",
    "lowBattery": False,
    "macAddress": "00:00:FE:ED:F0:0D",
    "matrixPower": True,
    "messageCount": 0,
    "minFreeHeapBytes": 39000000,
    "mirror": {
        "sharing": False,
        "source": "clock-hall.invalid",
        "sourceHeight": 10,
        "sourceWidth": 40,
        "state": "sizeMismatch",
        "viewers": 0,
    },
    "mqtt": {
        "attempts": 0,
        "connects": 0,
        "enabled": False,
        "endpoint": "",
        "error": None,
        "host": "",
        "lastError": None,
        "retryInMs": 0,
        "state": "disabled",
    },
    "resetReason": "software",
    "scriptHeapBudgetBytes": 3000000,
    "scriptHeapPool": "system",
    "scriptingRunning": True,
    "soc": "armv7l",
    "uid": "0000feedf00d",
    "update": {"error": "", "release": "1.4.1", "state": "confirmed"},
    "updateImage": "awtrix-ng-tc002.awup",
    "uptimeSeconds": 12,
    "usbPower": True,
    "version": "1.4.1",
    "wifi": {
        "attempts": 0,
        "connects": 5,
        "enabled": True,
        "endpoint": "198.51.100.8",
        "error": None,
        "host": "example-network",
        "lastError": None,
        "retryInMs": 0,
        "state": "connected",
    },
    "wifiRssi": -41,
}

# The pin rules of a chip that does not exist.
_GPIO: dict[str, Any] = {
    "adc1": [[9, 12]],
    "defaults": {"pinBuzzer": 22, "pinLdr": -1, "pinMatrix": 14},
    "inputOnly": [[17, 19]],
    "label": "Chip of this test",
    "matrix": [14, 2],
    "max": 23,
    "missing": [[20, 21]],
    "reserved": [{"hi": 4, "lo": 3, "why": "taken in this test"}],
    "rtc": [[5, 5], [15, 16]],
    "soc": "testchip",
    "strapping": [[1, 1], [22, 23]],
}
_NO_AUDIO: dict[str, Any] = dict.fromkeys(
    ("clip", "effect", "mp3", "radio", "rtttl", "song", "speech", "track", "url"),
    False,
)

# A clock with a wider display than it was started with, a buzzer and a player
# for tracks.
ESP32_CAPABILITIES: dict[str, Any] = {
    "audio": {**_NO_AUDIO, "rtttl": True, "track": True},
    "display": {
        "configurable": True,
        "estimatedWireTimeUs": 1234,
        "height": 10,
        "maxHeight": 12,
        "maxPixels": 960,
        "maxWidth": 80,
        "minHeight": 6,
        "minWidth": 24,
        "ready": True,
        "requestedHeight": 10,
        "requestedWidth": 48,
        "restartRequired": True,
        "width": 40,
        "wireTimeIsEstimate": True,
    },
    "effects": ["EffectOne", "EffectTwo"],
    "fonts": [{"ascent": 5, "descent": 1, "lineHeight": 6, "name": "tiny"}],
    "gpio": _GPIO,
    "microphone": False,
    "overlays": ["overlayOne"],
    "paletteEffects": ["EffectTwo"],
    "palettes": ["PaletteOne"],
    "platform": {"id": "esp32"},
    "scriptUpdates": True,
    "sensors": {"light": True},
    "transitions": ["TransitionOne", "TransitionTwo"],
}

# An ESP32 clock paired with a script host. It reports the modules of the script
# host as true, though it has none of their routes itself.
ESP32_PAIRED_CAPABILITIES: dict[str, Any] = {
    **ESP32_CAPABILITIES,
    "oauth": True,
    "secret": True,
    "tcp": True,
}
ESP32S3_PAIRED_CAPABILITIES: dict[str, Any] = {
    **ESP32_PAIRED_CAPABILITIES,
    "platform": {"id": "esp32s3"},
}

# A TC002 with scripts switched on, which offers every feature.
TC002_CAPABILITIES: dict[str, Any] = {
    "activation": True,
    "audio": {**dict.fromkeys(_NO_AUDIO, True), "speech": False, "track": False},
    "ble": True,
    "bootSound": True,
    "clockFaces": ["faceOne", "faceTwo"],
    "crypto": True,
    "display": {"configurable": False, "height": 20, "width": 60},
    "effects": ["EffectOne"],
    "enlargeApps": True,
    "fonts": [],
    "gamepad": True,
    "gamepadRemote": True,
    "gpio": None,
    "layout": True,
    "layouts": {
        "limits": {
            "assets": 6,
            "chartPoints": 40,
            "preparedBytes": 100000,
            "regions": 12,
            "scriptHandles": 6,
            "scriptHandlesPerScript": 3,
            "scrollers": 5,
            "textBytes": 900,
        },
        "version": 3,
    },
    "microphone": True,
    "mqttTls": True,
    "oauth": True,
    "overlays": [],
    "paletteEffects": [],
    "palettes": [],
    "platform": {"id": "tc002"},
    "scriptUpdates": True,
    "secret": True,
    "sensors": {"light": False},
    "tcp": True,
    "transitions": ["TransitionOne"],
    "voice": True,
}

# The Linux build without a board, which leaves out what it does not have.
LINUX_CAPABILITIES: dict[str, Any] = {
    "audio": _NO_AUDIO,
    "display": {"height": 10, "width": 44},
    "platform": {"id": "linux"},
    "scriptUpdates": True,
}

# A display that is switched off, with an overlay and the mood light.
DISPLAY_STATE: dict[str, Any] = {
    "power": False,
    "brightness": 33,
    "overlay": "thunder",
    "overlaySettings": {
        "speed": 1.75,
        "palette": ["#0A5C36", "#C8A21E", "#5B1E8F"],
        "blend": False,
    },
    "moodlight": {"color": "#1E90C8", "brightness": 45},
}

# A display that is switched on and has neither an overlay nor the mood light.
PLAIN_DISPLAY_STATE: dict[str, Any] = {
    "power": True,
    "brightness": 201,
    "overlay": None,
    "overlaySettings": {"speed": 1, "palette": None, "blend": True},
    "moodlight": None,
}


# An idle clock, as awtrix-linux reports it, with no station in the list.
IDLE_AUDIO_STATE: dict[str, Any] = {
    "radio": {
        "playing": False,
        "station": "",
        "title": "",
        "error": "",
        "underruns": 0,
        "decodeUs": 0,
        "starvedMs": 0,
        "bufferBytes": 0,
    },
    "app": {"playing": False, "name": "", "error": ""},
    "alert": {"playing": False, "name": "", "error": ""},
    "stations": [],
}

# A clock that plays a station, with a sound of an app and an error of an alert.
# The hosts are reserved, so that no address of a real stream appears.
AUDIO_STATE: dict[str, Any] = {
    "radio": {
        "playing": True,
        "station": "Example One",
        "title": "A Song",
        "error": "",
        "underruns": 3,
        "decodeUs": 1250,
        "starvedMs": 40,
        "bufferBytes": 16384,
    },
    "app": {"playing": True, "name": "chime", "error": ""},
    "alert": {"playing": False, "name": "", "error": "no decoder"},
    "stations": [
        {"name": "Example One", "url": "http://one.example.invalid/stream"},
        {"name": "Example Two", "url": "https://two.example.invalid/live.mp3"},
    ],
}


def screen_answer(width: int, height: int) -> dict[str, Any]:
    """Return the capture of a display of this size, with a color for every pixel.

    The colors follow no picture, but each one differs from all others, and the
    number of a pixel can be found from its color.
    """
    # An odd factor is coprime to 2**24, so no two pixels share a color.
    return {
        "width": width,
        "height": height,
        "pixels": [
            (index * 66051 + 658188) % 0x1000000 for index in range(width * height)
        ],
    }


# A built-in app and a pushed app with an icon.
BUILTIN_APP: dict[str, Any] = {
    "name": "Date",
    "enabled": True,
    "inLoop": True,
    "slot": None,
    "present": True,
    "origin": "builtin",
    "config": True,
}
PUSHED_APP: dict[str, Any] = {
    "name": "rain",
    "enabled": True,
    "inLoop": True,
    "slot": 2,
    "present": True,
    "origin": "pushed",
    "icon": "4711",
}
# A name that the order holds for an app that is gone.
ABSENT_APP: dict[str, Any] = {
    "name": "gone",
    "enabled": True,
    "inLoop": False,
    "slot": 0,
    "present": False,
    "origin": None,
}
# A module has few of the fields. The upstream documentation lists ``config`` for
# modules in its table of fields but not in its sentence about them, so the
# fixture leaves it out.
MODULE_APP: dict[str, Any] = {
    "name": "mathx",
    "import": "mathx",
    "origin": "module",
    "error": None,
    "meta": {
        "name": "Math extras",
        "desc": "",
        "author": "Tester",
        "version": "1.2",
        "icons": [],
        "requires": [],
        "needs": [],
        "display": None,
    },
}
# A script that works, and a script that stopped on an error.
SCRIPT_APP: dict[str, Any] = {
    "name": "clockface",
    "enabled": True,
    "inLoop": True,
    "slot": 1,
    "present": True,
    "origin": "script",
    "skipped": False,
    "config": True,
    "error": None,
    "meta": {
        "name": "Clock face",
        "desc": "Draws the time",
        "author": "Tester",
        "version": "0.3",
        "icons": ["sun", "moon"],
        "requires": [
            {"name": "mathx", "hub": "AbCdEf123456", "missing": False},
            {"name": "helper", "missing": True},
        ],
        "needs": [{"name": "audio.rtttl", "missing": True}],
        "display": {"width": 32, "height": 8, "fits": True},
    },
}
FAILED_SCRIPT_APP: dict[str, Any] = {
    "name": "broken",
    "enabled": True,
    "inLoop": False,
    "slot": None,
    "present": True,
    "origin": "script",
    "skipped": True,
    "error": {"message": "bad argument", "line": 12, "hook": "draw"},
}
# A script without a screen, and one that runs when it is asked for.
HEADLESS_SCRIPT_APP: dict[str, Any] = {
    "name": "listener",
    "enabled": True,
    "inLoop": False,
    "slot": None,
    "present": True,
    "origin": "script",
    "headless": True,
}
ON_DEMAND_SCRIPT_APP: dict[str, Any] = {
    "name": "oneshot",
    "enabled": True,
    "inLoop": False,
    "slot": None,
    "present": True,
    "origin": "script",
    "ondemand": True,
}
APP_LIST: list[dict[str, Any]] = [
    PUSHED_APP,
    ABSENT_APP,
    BUILTIN_APP,
    MODULE_APP,
    SCRIPT_APP,
    FAILED_SCRIPT_APP,
    HEADLESS_SCRIPT_APP,
    ON_DEMAND_SCRIPT_APP,
]


def _setting(
    key: str,
    type_: str,
    group: str,
    default: Any,
    value: Any,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "key": key,
        "type": type_,
        "group": group,
        "path": key.split("."),
        "default": default,
        "value": value,
        **extra,
    }


def _weekday_bar_settings() -> list[dict[str, Any]]:
    return [
        _setting("weekdayBar.show", "bool", "weekday", True, True),
        _setting("weekdayBar.startOnMonday", "bool", "weekday", True, True),
        _setting(
            "weekdayBar.weekendDays",
            "days",
            "weekday",
            ["sunday", "saturday"],
            ["sunday", "saturday"],
        ),
        _setting("weekdayBar.activeColor", "color", "weekday", 16777215, 16777215),
        _setting("weekdayBar.inactiveColor", "color", "weekday", 6710886, 6710886),
        _setting(
            "weekdayBar.weekendActiveColor", "color", "weekday", 16777215, 16777215
        ),
        _setting(
            "weekdayBar.weekendInactiveColor", "color", "weekday", 6710886, 6710886
        ),
    ]


# The settings of Time and Date as awtrix-linux listed them, and the answer for
# a built-in app that has none. Which settings a clock lists depends on it.
TIME_CONFIG: dict[str, Any] = {
    "name": "Time",
    "fields": [
        _setting("timeMode", "select", "time", 1, 1, options=[0, 1, 2, 3, 4, 5, 6]),
        _setting("time24h", "bool", "time", True, True),
        _setting("timeLeadingZero", "bool", "time", True, True),
        _setting("timeShowSeconds", "bool", "time", False, False),
        _setting("timeShowAmPm", "bool", "time", False, False),
        _setting(
            "timeSeparatorMode",
            "select",
            "time",
            "pulse",
            "pulse",
            options=["steady", "blink", "pulse"],
        ),
        _setting("timeColor", "color", "time", None, None, nullable=True),
        _setting("calendarHeaderColor", "color", "calendar", 16711680, 16711680),
        _setting("calendarTextColor", "color", "calendar", 0, 0),
        _setting("calendarBodyColor", "color", "calendar", 16777215, 16777215),
        *_weekday_bar_settings(),
    ],
    "warnings": [],
}
DATE_CONFIG: dict[str, Any] = {
    "name": "Date",
    "fields": [
        _setting(
            "dateOrder",
            "select",
            "date",
            "dayMonthYear",
            "dayMonthYear",
            options=["dayMonthYear", "monthDayYear", "yearMonthDay"],
        ),
        _setting(
            "dateSeparator",
            "select",
            "date",
            "dot",
            "dot",
            options=["dot", "slash", "dash"],
        ),
        _setting(
            "dateYearMode",
            "select",
            "date",
            "twoDigit",
            "twoDigit",
            options=["none", "twoDigit", "fourDigit"],
        ),
        _setting("dateShowWeekday", "bool", "date", False, False),
        _setting("dateMonthNames", "bool", "date", False, False),
        _setting("dateColor", "color", "date", None, None, nullable=True),
        *_weekday_bar_settings(),
    ],
    "warnings": [],
}
NO_SETTINGS_CONFIG: dict[str, Any] = {"name": "Status", "fields": [], "warnings": []}


def _bar(**changes: Any) -> dict[str, Any]:
    return {
        "show": True,
        "startOnMonday": True,
        "weekendDays": ["sunday", "saturday"],
        "activeColor": "#FFFFFF",
        "inactiveColor": "#666666",
        "weekendActiveColor": "#FFFFFF",
        "weekendInactiveColor": "#666666",
        **changes,
    }


# The settings of awtrix-linux, with the keys in the order that it sent them.
# The values are changed from what it sent, so that no field keeps its default.
SETTINGS_LINUX: dict[str, Any] = {
    "autoBrightness": True,
    "brightness": 90,
    "autoTransition": False,
    "textColor": "#33CC99",
    "transitionEffect": "Zoom",
    "transitionDirection": "reverse",
    "transitionDurationMs": 450,
    "appDurationMs": 5200,
    "timeMode": 3,
    "calendarHeaderColor": "#0000FF",
    "calendarTextColor": "#111111",
    "calendarBodyColor": "#EEEEEE",
    "time24h": False,
    "timeLeadingZero": False,
    "timeShowSeconds": True,
    "timeShowAmPm": True,
    "timeSeparatorMode": "blink",
    "dateOrder": "yearMonthDay",
    "dateSeparator": "dash",
    "dateYearMode": "fourDigit",
    "dateShowWeekday": True,
    "dateMonthNames": True,
    "useCelsius": False,
    "blockNavigation": True,
    "uppercase": False,
    "timeColor": None,
    "dateColor": "#ABCDEF",
    "humidityColor": None,
    "temperatureColor": "#FF8800",
    "batteryColor": None,
    "volume": 35,
    "radioVolume": 45,
    "appVolume": 55,
    "alertVolume": 65,
    "saturation": 80,
    "gamma": 2.25,
    "colorCorrection": None,
    "colorTint": "#FFE0C0",
    "clockFace": "ring",
    "musicSource": "playback",
    "calendarAnimation": False,
    "bootSound": False,
    "enlargeApps": False,
    "scroll": {
        "mode": "loop",
        "direction": "right",
        "entry": "offscreen",
        "whenFits": "scroll",
        "speed": 150,
        "gap": 12,
        "holdMs": 400,
    },
    "weekdayBar": _bar(show=False, weekendDays=["monday", "friday"]),
    "dateWeekdayBar": _bar(startOnMonday=False, activeColor="#00FF00"),
}

# What the upstream documentation lists for one platform only. Neither of the
# two answers below was seen on a clock: they follow the documentation.
_TC002_ONLY = {
    "clockFace",
    "calendarAnimation",
    "enlargeApps",
    "bootSound",
    "musicSource",
    "radioVolume",
}
# An ESP32 clock without the keys of the TC002 and with its own values.
SETTINGS_E: dict[str, Any] = {
    **{k: v for k, v in SETTINGS_LINUX.items() if k not in _TC002_ONLY},
    "brightness": 200,
    "autoTransition": True,
    "gamma": 1,
    "timeColor": "#102030",
    "scroll": {**SETTINGS_LINUX["scroll"], "mode": "wrap", "speed": 100},
}
# A TC002 clock: the keys of the TC002 and no time mode, which it does not have.
SETTINGS_T: dict[str, Any] = {
    **{k: v for k, v in SETTINGS_LINUX.items() if k != "timeMode"},
    "brightness": 30,
    "textColor": "#FEDCBA",
    "enlargeApps": True,
    "clockFace": "flap",
    "musicSource": "microphone",
    "gamma": 1.9,
}

# The system configuration of awtrix-linux without secrets, with the keys in the
# order that it sent them. Most values are changed from what it sent, so that
# few fields keep their default. It sent whole numbers for some floats.
SYSTEM_LINUX: dict[str, Any] = {
    "wifiSsid": "net-a",
    "netStatic": True,
    "ip": "192.0.2.10",
    "gateway": "192.0.2.1",
    "subnet": "255.255.255.0",
    "dns1": "192.0.2.2",
    "dns2": "192.0.2.3",
    "wifiConnectTimeout": 15000,
    "wifiRoamRssi": -70,
    "mqttEnabled": True,
    "mqttHost": "broker.example",
    "mqttPort": 8883,
    "mqttUser": "user-a",
    "mqttPrefix": "awtrix",
    "haDiscovery": True,
    "haPrefix": "homeassistant",
    "ntpServer": "pool.ntp.org",
    "tz": "CET-1CEST,M3.5.0,M10.5.0/3",
    "tzName": "Europe/Berlin",
    "hostname": "clock-a",
    "webPort": 8081,
    "authEnabled": True,
    "authUser": "user-b",
    "tempOffset": -1.5,
    "humOffset": 2,
    "batteryDividerRatio": 1.789999962,
    "lowBatteryThreshold": 15,
    "minBrightness": 10,
    "maxBrightness": 220,
    "ldrFactor": 1.5,
    "ldrGamma": 2,
    "ldrOnGround": True,
    "brightnessSmoothing": 10000,
    "swapButtons": True,
    "dfplayer": True,
    "buttonCallback": "http://callback.example/",
    "artnet": True,
    "mirrorShare": True,
    "mirrorShareApps": "*",
    "mirrorShareNotifications": True,
    "mirrorFrom": "mirror-a",
    "mirrorFromApps": "*",
    "mirrorFromNotifications": True,
    "statsInterval": 10000,
    "tempDecimals": 1,
    "debugMode": True,
    "scriptingEnabled": True,
    "scriptHost": "host.example",
    "mqttTls": True,
    "mqttTlsPin": "aa:bb",
}
