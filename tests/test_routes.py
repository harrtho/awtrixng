"""Tests that the table of routes agrees with the builders and the specification.

A builder is a public function of ``awtrixng._requests`` that is annotated to
return an ``Operation``. No other code may call ``Operation``, or
``dataclasses.replace``, which would copy one with other values, so that no
builder is overlooked.
"""

import ast
import importlib
import importlib.util
import inspect
import pkgutil
import re
from collections.abc import Callable
from collections.abc import Set as AbstractSet
from pathlib import Path
from types import ModuleType
from typing import get_origin, get_type_hints

import pytest

import awtrixng
from awtrixng import _requests
from awtrixng._requests.audio import play_clip, upload_mp3
from awtrixng._requests.base import BodyLimit, Operation
from awtrixng._requests.files import upload_file
from awtrixng._requests.firmware import update_firmware
from awtrixng._requests.icons import set_icon_origin
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng._requests.maintenance import restore_backup
from awtrixng._requests.mqtt_tls import set_mqtt_tls_ca
from awtrixng._requests.oauth import finish_sign_in, set_client
from awtrixng._requests.scripts import (
    install_script,
    update_script,
    upload_script_sound,
)
from awtrixng._requests.secrets import set_secrets
from awtrixng._requests.speech import upload_speech_voice
from awtrixng._requests.voice import update_voice
from awtrixng._transport import client_config, request_arguments
from tests.routes import ROUTES, WEB_UI_ROUTES, Route

_PARAMETER = re.compile(r"\{[a-z_]+\}")
_PACKAGE = Path(awtrixng.__file__).parent
_SPECIFICATION = Path(__file__).parent.parent / "feature-specification.md"


# What "*" stands for: one or more segments, none of them empty, "." or "..".
_WILDCARD = r"(?!\.{1,2}(?:/|$))[^/]+(?:/(?!\.{1,2}(?:/|$))[^/]+)*"


def _matches(template: str, path: str) -> bool:
    """Return whether a path is the one of a template.

    A name in braces stands for one segment, and ``*`` for one or more.
    """
    literals = _PARAMETER.split(template)
    pattern = "[^/]+".join(
        re.escape(literal).replace(r"\*", _WILDCARD) for literal in literals
    )
    return re.fullmatch(pattern, path) is not None


@pytest.mark.parametrize(
    "path",
    ["/ICONS/a.gif", "/ICONS/a/b.gif", "/ICONS/a/b/c", "/ICONS/.a", "/ICONS/a%2Fb"],
)
def test_a_wildcard_stands_for_one_or_more_names(path: str) -> None:
    assert _matches("/ICONS/*", path)


@pytest.mark.parametrize(
    "path",
    [
        "/ICONS",
        "/ICONS/",
        "/ICONS//a.gif",
        "/ICONS/a.gif/",
        "/ICONS/./a.gif",
        "/ICONS/../a.gif",
        "/ICONS/a/..",
        "/ICONS/a/./b",
        "/MELODIES/a.gif",
        "/icons/a.gif",
        "/ICONS/*x/",
    ],
)
def test_a_wildcard_does_not_stand_for_an_empty_or_dot_segment(path: str) -> None:
    assert not _matches("/ICONS/*", path)


def test_a_template_without_a_wildcard_is_taken_as_it_is() -> None:
    assert _matches("/radio.json", "/radio.json")
    assert not _matches("/radio.json", "/radioxjson")
    assert not _matches("/a/{name}", "/a/b/c")


def _request_modules() -> list[ModuleType]:
    return [
        importlib.import_module(f"{_requests.__name__}.{info.name}")
        for info in pkgutil.iter_modules(_requests.__path__)
    ]


def _builder_names(module: ModuleType) -> set[str]:
    """Return the names of the builders of a module."""
    return {
        name
        for name, value in vars(module).items()
        if not name.startswith("_")
        and inspect.isfunction(value)
        and value.__module__ == module.__name__
        and get_origin(get_type_hints(value).get("return")) is Operation
    }


def _builders() -> set[Callable[..., object]]:
    return {
        getattr(module, name)
        for module in _request_modules()
        for name in _builder_names(module)
    }


def _imported_names(tree: ast.Module, module: str, name: str) -> set[str]:
    """Return the names under which a module imports a name from another."""
    return {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == module
        for alias in node.names
        if alias.name == name
    }


def _module_names(tree: ast.Module, module: str) -> set[str]:
    """Return the names under which a module imports another one."""
    return {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name == module
    }


def _is_operation(called: ast.expr, names: AbstractSet[str]) -> bool:
    # Operation[str](...) creates one as well.
    if isinstance(called, ast.Subscript):
        called = called.value
    if isinstance(called, ast.Name):
        return called.id in names
    return isinstance(called, ast.Attribute) and called.attr == "Operation"


def _is_replace(
    called: ast.expr, names: AbstractSet[str], modules: AbstractSet[str]
) -> bool:
    if isinstance(called, ast.Name):
        return called.id in names
    # Other objects, such as texts, have a method of this name.
    return (
        isinstance(called, ast.Attribute)
        and called.attr == "replace"
        and isinstance(called.value, ast.Name)
        and called.value.id in modules
    )


def _constructions_outside(source: str, builders: AbstractSet[str]) -> list[int]:
    """Return the lines of a module that create an operation outside a builder.

    Every call of ``dataclasses.replace`` counts, as the source does not tell
    what is copied.
    """
    tree = ast.parse(source)
    # The names under which the module knows the class and the function.
    classes = {"Operation"} | {
        alias.asname
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == "Operation" and alias.asname is not None
    }
    functions = _imported_names(tree, "dataclasses", "replace")
    modules = _module_names(tree, "dataclasses")
    return [
        node.lineno
        for statement in tree.body
        if not (isinstance(statement, ast.FunctionDef) and statement.name in builders)
        for node in ast.walk(statement)
        if isinstance(node, ast.Call)
        and (
            _is_operation(node.func, classes)
            or _is_replace(node.func, functions, modules)
        )
    ]


def _specified_routes() -> dict[str, set[tuple[str, str]]]:
    """Return the methods and paths of each feature in section 4."""
    text = _SPECIFICATION.read_text(encoding="utf-8")
    section = text.split("\n## 4. ")[1].split("\n## 5. ")[0]
    routes: dict[str, set[tuple[str, str]]] = {}
    for line in section.splitlines():
        # The cells between the bars: ID, feature, operation and more.
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if not cells or re.fullmatch(r"F[0-9]{2}", cells[0]) is None:
            continue
        method = ""
        routes[cells[0]] = set()
        for operation in re.findall(r"`([^`]+)`", cells[2]):
            # Further paths of a feature can leave the method out.
            *given, path = operation.split()
            method = given[0] if given else method
            routes[cells[0]].add((method, path))
    return routes


_SPECIFIED = _specified_routes()


@pytest.mark.parametrize(
    "route", ROUTES, ids=[f"{route.method} {route.path}" for route in ROUTES]
)
def test_builder_requests_its_route(route: Route) -> None:
    operation = route.builder(**route.arguments)

    assert operation.method == route.method
    assert _matches(route.path, operation.path), operation.path


# The body limit of a route that does not keep the default for JSON bodies. A
# route that sends raw or multipart content must be listed here.
_BODY_LIMITS: dict[Callable[..., Operation[object]], BodyLimit | int] = {
    play_clip: LARGE_LIMIT,
    upload_file: BodyLimit.NONE,
    upload_mp3: BodyLimit.NONE,
    set_icon_origin: 1024,
    set_mqtt_tls_ca: 6 * 65536 + 64,
    finish_sign_in: 8192,
    set_client: 8192,
    set_secrets: 16384,
    update_voice: 8192,
    upload_speech_voice: LARGE_LIMIT,
    install_script: BodyLimit.NONE,
    update_script: BodyLimit.NONE,
    upload_script_sound: BodyLimit.NONE,
    restore_backup: BodyLimit.NONE,
    update_firmware: BodyLimit.NONE,
}


@pytest.mark.parametrize(
    "route", ROUTES, ids=[f"{route.method} {route.path}" for route in ROUTES]
)
def test_route_has_its_body_limit(route: Route) -> None:
    operation = route.builder(**route.arguments)

    expected = _BODY_LIMITS.get(route.builder, BodyLimit.PLATFORM)
    assert operation.body_limit == expected
    if operation.content is not None or operation.files:
        assert route.builder in _BODY_LIMITS
        assert operation.body_limit is not BodyLimit.PLATFORM


def test_body_limits_are_of_routes() -> None:
    assert set(_BODY_LIMITS) <= {route.builder for route in ROUTES}


def test_every_builder_has_a_route() -> None:
    builders = _builders()

    assert builders
    assert builders == {route.builder for route in ROUTES}


@pytest.mark.parametrize(
    "route", ROUTES, ids=[f"{route.method} {route.path}" for route in ROUTES]
)
def test_route_has_its_web_ui_header(route: Route) -> None:
    operation = route.builder(**route.arguments)

    assert operation.web_ui_header == WEB_UI_ROUTES.get(route.builder)


def test_web_ui_routes_are_of_routes() -> None:
    assert set(WEB_UI_ROUTES) <= {route.builder for route in ROUTES}


# The only headers that a route may send besides those of the web UI.
_OTHER_HEADERS = {"content-type", "accept-encoding"}


@pytest.mark.parametrize("allowed", [False, True])
@pytest.mark.parametrize(
    "route", ROUTES, ids=[f"{route.method} {route.path}" for route in ROUTES]
)
def test_only_web_ui_routes_send_the_web_ui_headers(
    route: Route, allowed: bool
) -> None:
    config = client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=1.0,
        upload_timeout=1.0,
        max_retries=0,
        allow_web_ui_routes=allowed,
    )
    operation = route.builder(**route.arguments)
    if operation.web_ui_header is not None and not allowed:
        return

    names = {name.lower() for name in request_arguments(config, operation)["headers"]}

    if operation.web_ui_header is None:
        # A route with a pairing key sends it, and nothing else, as its login.
        keyed = {"authorization"} if operation.bearer is not None else set()
        assert names <= _OTHER_HEADERS | keyed
    else:
        assert names - _OTHER_HEADERS == {"origin", operation.web_ui_header.lower()}


def _web_ui_features() -> set[str]:
    """Return the features that section 4 ties to the web UI decision D4."""
    text = _SPECIFICATION.read_text(encoding="utf-8")
    section = text.split("\n## 4. ")[1].split("\n## 5. ")[0]
    features = set()
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if cells and re.fullmatch(r"F[0-9]{2}", cells[0]) and "D4" in cells[-1]:
            features.add(cells[0])
    return features


def test_web_ui_routes_are_those_of_the_decision_in_the_specification() -> None:
    web_ui = {route.feature for route in ROUTES if route.builder in WEB_UI_ROUTES}
    in_table = {route.feature for route in ROUTES}

    assert _web_ui_features()
    assert web_ui == _web_ui_features() & in_table


def test_no_route_is_listed_twice() -> None:
    rows = [(route.method, route.path, route.builder) for route in ROUTES]

    assert len(set(rows)) == len(rows)


@pytest.mark.parametrize(
    "route", ROUTES, ids=[f"{route.feature} {route.path}" for route in ROUTES]
)
def test_route_is_one_of_its_feature(route: Route) -> None:
    assert (route.method, route.path) in _SPECIFIED.get(route.feature, set())


def test_every_feature_of_the_specification_is_found() -> None:
    assert sorted(_SPECIFIED) == [f"F{number:02}" for number in range(1, 98)]
    for routes in _SPECIFIED.values():
        assert routes
        for method, path in routes:
            assert method in {"GET", "POST", "PUT", "PATCH", "DELETE"}
            assert path.startswith("/")


@pytest.mark.parametrize(
    ("feature", "routes"),
    [
        ("F02", {("GET", "/api/v1/version")}),
        ("F15", {("DELETE", "/api/v1/indicators/{id}")}),
        (
            "F48",
            {
                ("GET", path)
                for path in (
                    "/ICONS/*",
                    "/MELODIES/*",
                    "/PALETTES/*",
                    "/MP3/*",
                    "/SCRIPTS/*",
                    "/apploop.json",
                    "/radio.json",
                )
            },
        ),
    ],
)
def test_routes_of_a_feature_are_read(
    feature: str, routes: set[tuple[str, str]]
) -> None:
    assert _SPECIFIED[feature] == routes


def test_operations_are_only_created_by_builders() -> None:
    builders = {
        Path(str(module.__file__)): _builder_names(module)
        for module in _request_modules()
    }
    outside = [
        f"{path.relative_to(_PACKAGE)}:{line}"
        for path in sorted(_PACKAGE.rglob("*.py"))
        for line in _constructions_outside(
            path.read_text(encoding="utf-8"), builders.get(path, set())
        )
    ]

    assert outside == []


_IMPORT = "from awtrixng._requests.base import Operation, parse_text\n"
_CREATE = 'Operation(method="GET", path="/a", parse=parse_text)'


def _outside_in(source: str, folder: Path) -> list[int]:
    """Check a module that consists of the given source, written to a folder."""
    path = folder / "sample.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("sample", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return _constructions_outside(source, _builder_names(module))


@pytest.mark.parametrize(
    "source",
    [
        f"def build() -> Operation[str]:\n    return {_CREATE}",
        (
            "def build(name: str = '') -> Operation[str]:\n"
            "    def create() -> Operation[str]:\n"
            f"        return {_CREATE}\n"
            "    return create()"
        ),
        "def read() -> None:\n    parse_text",
        (
            "from dataclasses import replace\n"
            "def build() -> Operation[str]:\n"
            f"    return replace({_CREATE}, path='/b')"
        ),
        # The method of a text, not the function of dataclasses.
        (
            "from dataclasses import dataclass\n"
            "def read(text: str) -> str:\n"
            "    return text.replace('a', 'b')"
        ),
    ],
)
def test_builder_may_create_an_operation(source: str, tmp_path: Path) -> None:
    assert _outside_in(_IMPORT + source, tmp_path) == []


@pytest.mark.parametrize(
    "source",
    [
        f"def _build() -> Operation[str]:\n    return {_CREATE}",
        f"def build() -> Operation[str] | None:\n    return {_CREATE}",
        f"def build():\n    return {_CREATE}",
        f"async def build() -> Operation[str]:\n    return {_CREATE}",
        f"OPERATION = {_CREATE}",
        f"class Resource:\n    def read(self) -> None:\n        send({_CREATE})",
        (
            f"def build() -> Operation[str]:\n    return {_CREATE}\n"
            f"def read() -> None:\n    send({_CREATE})"
        ),
        (
            "from awtrixng._requests.base import Operation as Request\n"
            'OTHER = Request(method="GET", path="/a", parse=parse_text)'
        ),
        f"from awtrixng._requests import base\nOTHER = base.{_CREATE}",
        'OTHER = Operation[str](method="GET", path="/a", parse=parse_text)',
        (
            "from dataclasses import replace\n"
            "def read(operation: Operation[str]) -> None:\n"
            "    send(replace(operation, path='/b'))"
        ),
        (
            "from dataclasses import replace as copy\n"
            "def read(operation: Operation[str]) -> None:\n"
            "    send(copy(operation, path='/b'))"
        ),
        (
            "import dataclasses\n"
            "def read(operation: Operation[str]) -> None:\n"
            "    send(dataclasses.replace(operation, path='/b'))"
        ),
        (
            "import dataclasses as records\n"
            "def read(operation: Operation[str]) -> None:\n"
            "    send(records.replace(operation, path='/b'))"
        ),
    ],
)
def test_operation_created_elsewhere_is_found(source: str, tmp_path: Path) -> None:
    assert len(_outside_in(_IMPORT + source, tmp_path)) == 1
