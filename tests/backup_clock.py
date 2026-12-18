"""A made-up clock for the tests of the backup, as a handler of a mock transport.

It answers by method and path, keeps every request, and holds a few things that a
backup reads, so that a test sets only what it needs. It is only for the tests.
"""

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl

import httpx

from tests.answers import LINUX_CAPABILITIES, SETTINGS_LINUX, SYSTEM_LINUX

Reply = httpx.Response | Callable[[httpx.Request], httpx.Response]


def reply(status: int, body: Any, **headers: str) -> httpx.Response:
    """Return an answer with a JSON body, or with raw bytes for a ``bytes`` body."""
    if isinstance(body, bytes):
        return httpx.Response(status, content=body, headers=headers)
    return httpx.Response(status, json=body, headers=headers)


def storage(message: str) -> Callable[[httpx.Request], httpx.Response]:
    """Return a route that answers 507 ``insufficientStorage`` with ``message``."""
    return lambda request: reply(
        507, {"error": {"code": "insufficientStorage", "message": message}}
    )


def missing(request: httpx.Request | None = None) -> httpx.Response:
    """Return the answer of a clock to a route that does not know the file."""
    return reply(404, {"error": {"code": "notFound", "message": "file not found"}})


def key_of(request: httpx.Request) -> str:
    """Return ``METHOD /path`` or ``METHOD /path?name=value`` of a request."""
    query = "&".join(f"{k}={v}" for k, v in parse_qsl(request.url.query.decode()))
    return f"{request.method} {request.url.path}" + (f"?{query}" if query else "")


@dataclass
class Script:
    """A script that the made-up clock holds."""

    source: str = "return nil"
    # The fields of its settings, as the clock lists them: key, type, label,
    # default and value.
    config: list[dict[str, Any]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    sounds: dict[str, bytes] = field(default_factory=dict)
    error: dict[str, Any] | None = None


class BackupClock:
    """A handler that answers from a table and keeps what it was asked.

    ``routes`` maps ``"GET /api/v1/settings"``, with a query as
    ``"GET /api/v1/files?dir=/ICONS"``, to an answer or to a function of the
    request. A request without a route is answered with 404 and noted in
    ``unrouted``, so that a test can say that nothing else was asked.
    """

    def __init__(self, routes: Mapping[str, Reply] | None = None) -> None:
        self.routes: dict[str, Reply] = {
            "GET /api/v1/capabilities": reply(200, LINUX_CAPABILITIES),
            "GET /api/v1/version": reply(200, {"version": "1.3.0"}),
            "GET /api/v1/settings": reply(200, SETTINGS_LINUX),
        }
        self.routes.update(routes or {})
        self.requests: list[httpx.Request] = []
        self.unrouted: list[str] = []
        # The files of the folders, by folder and name, and the links of icons.
        self.folders: dict[str, dict[str, bytes]] = {}
        # Files that are listed and gone when they are read, by path.
        self.vanished: set[str] = set()
        self.origins: list[dict[str, str]] = []
        self.scripts: dict[str, Script] = {}
        # The file of the order of the apps, if the clock has one, and the stations.
        self.apploop: bytes | None = None
        # The system configuration, and the secrets that come with ``secrets=1``
        # or, if ``leak_secrets`` is true, with every read.
        self.system: dict[str, Any] = dict(SYSTEM_LINUX)
        self.system_secrets: dict[str, str] = {
            "wifiPass": "wifi-pass-1",
            "mqttPass": "mqtt-pass-1",
            "authPass": "auth-pass-1",
            "scriptHostKey": "a" * 64,
        }
        self.leak_secrets = False
        self.stations: list[dict[str, str]] = []
        # The bodies of the changes of the settings.
        self.settings_changes: list[dict[str, Any]] = []
        # The bodies of the changes of the system configuration.
        self.system_changes: list[dict[str, Any]] = []

    def set(self, key: str, answer: Reply) -> None:
        """Put or replace the answer of a route."""
        self.routes[key] = answer

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = key_of(request)
        answer = self.routes.get(key)
        if answer is None:
            return self._stored(request, key)
        return answer(request) if callable(answer) else answer

    def _stored(self, request: httpx.Request, key: str) -> httpx.Response:
        """Answer from the files and links that the clock holds, or with 404."""
        path = request.url.path
        if request.method != "GET":
            written = self._written(request, path)
            if written is not None:
                return written
        if request.method == "GET" and path == "/api/v1/files":
            folder = request.url.params["dir"]
            files = self.folders.get(folder.lstrip("/"), {})
            listing = [
                {"name": name, "size": len(data)} for name, data in files.items()
            ]
            return reply(
                200, {"files": listing, "usedBytes": 16, "totalBytes": 8388608}
            )
        if request.method == "GET" and path == "/api/v1/icons/origins":
            return reply(200, {"icons": self.origins})
        if request.method == "GET" and path == "/api/v1/system":
            asked = "secrets" in request.url.params or self.leak_secrets
            return reply(200, {**self.system, **(self.system_secrets if asked else {})})
        if request.method == "GET" and path == "/apploop.json" and self.apploop:
            return reply(200, self.apploop)
        if request.method == "GET" and path == "/api/v1/audio/stations":
            return reply(200, {"stations": self.stations})
        answer = self._script(request, path)
        if answer is not None:
            return answer
        folder, _, name = path.lstrip("/").partition("/")
        if request.method == "GET" and folder == "SCRIPTS":
            owner, _, sound = name.partition("/")
            script = self.scripts.get(owner)
            if script is not None and sound in script.sounds:
                return reply(200, script.sounds[sound])
        if request.method == "GET" and name in self.folders.get(folder, {}):
            if path in self.vanished:
                return missing()
            return reply(200, self.folders[folder][name])
        self.unrouted.append(key)
        return missing()

    def _script(self, request: httpx.Request, path: str) -> httpx.Response | None:
        """Answer a read of the apps and of a script, or return ``None``."""
        if request.method != "GET":
            return None
        if path == "/api/v1/apps":
            builtin = [
                {"name": name, "enabled": True, "origin": "builtin", "present": True}
                for name in ("Time", "Date")
            ]
            scripts = [
                {
                    "name": name,
                    "enabled": True,
                    "origin": "script",
                    "present": True,
                    **({"error": script.error} if script.error else {}),
                }
                for name, script in self.scripts.items()
            ]
            return reply(200, [*builtin, *scripts])
        parts = path.removeprefix("/api/v1/apps/").split("/")
        if not path.startswith("/api/v1/apps/") or len(parts) == 0:
            return None
        if parts[0] == "script" and len(parts) >= 2:
            script = self.scripts.get(parts[1])
            if script is None:
                return reply(
                    404, {"error": {"code": "notFound", "message": "no such script"}}
                )
            if len(parts) == 2:
                return reply(
                    200, script.source.encode(), **{"content-type": "text/plain"}
                )
            if parts[2:] == ["sounds"]:
                files = [
                    {
                        "name": name,
                        "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                    for name, data in script.sounds.items()
                ]
                return reply(
                    200, {"files": files, "usedBytes": 16, "totalBytes": 8388608}
                )
        if len(parts) == 2 and parts[1] in ("config", "data"):
            script = self.scripts.get(parts[0])
            if script is None:
                return reply(
                    404, {"error": {"code": "notFound", "message": "no such script"}}
                )
            if parts[1] == "data":
                return reply(200, script.data)
            return reply(
                200, {"name": parts[0], "fields": script.config, "warnings": []}
            )
        return None

    def _written(self, request: httpx.Request, path: str) -> httpx.Response | None:
        """Take a write of a file, a link or a script, or return ``None``."""
        if request.method == "POST" and path == "/api/v1/files":
            name, data = _upload_of(request)
            folder = request.url.params["dir"].lstrip("/")
            self.folders.setdefault(folder, {})[name] = data
            return reply(200, {"ok": True})
        if request.method == "PATCH" and path == "/api/v1/settings":
            self.settings_changes.append(json.loads(request.content))
            return reply(200, SETTINGS_LINUX)
        if request.method == "PUT" and path == "/api/v1/system":
            changes = json.loads(request.content)
            self.system_changes.append(changes)
            self.system.update(
                {k: v for k, v in changes.items() if k not in self.system_secrets}
            )
            return reply(200, self.system)
        if request.method == "PUT" and path == "/api/v1/apps/order":
            self.apploop = request.content
            return reply(200, {"ok": True})
        if request.method == "PUT" and path == "/api/v1/audio/stations":
            self.stations = json.loads(request.content)["stations"]
            return reply(200, {"ok": True})
        if request.method == "PUT" and path == "/api/v1/icons/origins":
            link = json.loads(request.content)
            self.origins = [o for o in self.origins if o["name"] != link["name"]]
            self.origins.append(link)
            return reply(200, {"ok": True})
        parts = path.removeprefix("/api/v1/apps/").split("/")
        if not path.startswith("/api/v1/apps/"):
            return None
        if request.method == "PUT" and parts[0] == "script" and len(parts) == 2:
            script = self.scripts.setdefault(parts[1], Script())
            script.source = request.content.decode()
            return reply(200, {"ok": True, "name": parts[1], "error": script.error})
        if (
            request.method == "POST"
            and parts[0] == "script"
            and parts[2:] == ["sounds"]
        ):
            name, data = _upload_of(request)
            self.scripts.setdefault(parts[1], Script()).sounds[name] = data
            return reply(200, {"ok": True})
        if request.method == "PATCH" and len(parts) == 2 and parts[0] in self.scripts:
            script = self.scripts[parts[0]]
            changes = json.loads(request.content)
            if parts[1] == "data":
                script.data.update(changes)
            else:
                script.config = [
                    {**f, "value": changes.get(f["key"], f["value"])}
                    for f in script.config
                ]
            return reply(200, {"ok": True, "name": parts[0], "error": script.error})
        return None

    @property
    def keys(self) -> list[str]:
        """Return the method and path of every request, in order."""
        return [key_of(request) for request in self.requests]

    def bodies(self, key: str) -> list[Any]:
        """Return the JSON bodies of the requests of one route."""
        return [
            json.loads(request.content)
            for request in self.requests
            if key_of(request) == key
        ]


def _upload_of(request: httpx.Request) -> tuple[str, bytes]:
    """Return the file name and the content of the one file of a multipart body."""
    body = request.content
    head, _, rest = body.partition(b"\r\n\r\n")
    name = re.search(rb'filename="([^"]*)"', head)
    assert name is not None
    boundary = head.split(b"\r\n", 1)[0]
    return name.group(1).decode(), rest.rsplit(b"\r\n" + boundary, 1)[0]
