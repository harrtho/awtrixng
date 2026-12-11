"""Tests for the script that compares the routes with an OpenAPI file."""

import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

import pytest

from scripts.check_upstream_routes import Route, main, missing_from, upstream_routes
from tests.routes import ROUTES

_ROOT = Path(__file__).parent.parent
_OWN_ROUTES = {(route.method, route.path) for route in ROUTES}


def _openapi(folder: Path, routes: Iterable[Route]) -> Path:
    """Write an OpenAPI file with the given routes and return its path."""
    paths: dict[str, list[str]] = {}
    for method, path in sorted(routes):
        paths.setdefault(path, []).append(method.lower())
    lines = ["openapi: 3.1.0", "paths:"]
    for path, methods in paths.items():
        lines.append(f'  "{path}":')
        lines += [f"    {method}: {{summary: made up}}" for method in methods]
    file = folder / "openapi.yaml"
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file


def test_routes_of_a_document_are_read() -> None:
    document = {
        "paths": {
            "/things": {"get": {}, "post": {}, "summary": "made up"},
            "/things/{id}": {
                "parameters": [],
                "delete": {},
                "patch": {},
                "put": {},
                "x-note": "made up",
            },
        }
    }

    assert upstream_routes(document) == {
        ("GET", "/things"),
        ("POST", "/things"),
        ("DELETE", "/things/{id}"),
        ("PATCH", "/things/{id}"),
        ("PUT", "/things/{id}"),
    }


@pytest.mark.parametrize(
    "document",
    [
        None,
        "paths",
        [],
        {},
        {"paths": None},
        {"paths": {}},
        {"paths": []},
        {"paths": {"/things": None}},
        {"paths": {"/things": ["get"]}},
        {"paths": {1: {"get": {}}}},
        {"paths": {"/things": {"$ref": "#/components/pathItems/Things"}}},
    ],
)
def test_document_without_readable_routes_is_rejected(document: object) -> None:
    with pytest.raises(ValueError):
        upstream_routes(document)


def test_missing_routes_are_ordered_by_path() -> None:
    routes = [("PUT", "/b"), ("GET", "/c"), ("GET", "/b"), ("POST", "/a")]

    assert missing_from(routes, [("GET", "/c")]) == [
        ("POST", "/a"),
        ("GET", "/b"),
        ("PUT", "/b"),
    ]


@pytest.mark.parametrize(
    ("route", "other", "same"),
    [
        (("GET", "/a/{name}"), ("GET", "/a/{id}"), True),
        (("GET", "/a/{id}/b/{key}"), ("GET", "/a/{x}/b/{y}"), True),
        (("GET", "/a/{name}"), ("PUT", "/a/{name}"), False),
        (("GET", "/a/{name}"), ("GET", "/a/name"), False),
        (("GET", "/a/{name}"), ("GET", "/a/{name}/b"), False),
        (("GET", "/a"), ("GET", "/a/"), False),
    ],
)
def test_names_of_parameters_do_not_count(
    route: Route, other: Route, same: bool
) -> None:
    assert missing_from([route], [other]) == ([] if same else [route])


def test_same_routes_are_no_difference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES)

    assert main([str(file)]) == 0
    assert capsys.readouterr().out == "No differences.\n"


def test_differences_are_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    upstream = _OWN_ROUTES - {("GET", "/version")}
    file = _openapi(tmp_path, upstream | {("POST", "/made-up/{id}")})

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 1\n"
        "  POST /made-up/{id}\n"
        "Only in the package: 1\n"
        "  GET /version\n"
    )


def test_route_that_only_the_file_has_is_a_difference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES | {("POST", "/made-up")})

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 1\n  POST /made-up\nOnly in the package: 0\n"
    )


def test_route_that_only_the_package_has_is_a_difference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES - {("GET", "/version")})

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 0\nOnly in the package: 1\n  GET /version\n"
    )


def test_paths_are_printed_with_escapes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Written as escapes of YAML, which stand for a lone surrogate, a line break
    # and the start of a control sequence of a terminal.
    paths = (r"/a\ud800", r"/b\nc", r"/c\e[31m")
    file = _openapi(tmp_path, _OWN_ROUTES | {("GET", path) for path in paths})

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 3\n"
        "  GET /a\\ud800\n"
        "  GET /b\\nc\n"
        "  GET /c\\x1b[31m\n"
        "Only in the package: 0\n"
    )


@pytest.mark.parametrize(
    "content",
    [
        None,
        b"",
        b"paths: [unclosed",
        b"openapi: 3.1.0",
        b"\xff",
        # A tag that would run code with an unsafe loader, which would turn it
        # into paths that can be used.
        b'paths: !!python/object/apply:builtins.dict [[["/a", {}]]]',
        # Values that the loader fails on with errors of its own code.
        b"paths: !!bool maybe",
        b'paths: !!int ""',
        b"paths: !!timestamp nope",
        b"paths: " + b"[" * 10_000,
        # Of two equal keys, the later one would hide the routes of the other.
        b'paths:\n  /a: {get: {}}\n  "/a": {put: {}}',
        b"paths:\n  /a: {get: {}, get: {}}",
    ],
    ids=[
        "no file",
        "empty",
        "no YAML",
        "no paths",
        "no text",
        "unsafe tag",
        "bad bool",
        "empty int",
        "bad timestamp",
        "nested too deeply",
        "path twice",
        "method twice",
    ],
)
def test_file_that_cannot_be_used_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    file = tmp_path / "openapi.yaml"
    if content is not None:
        file.write_bytes(content)

    with pytest.raises(SystemExit) as caught:
        main([str(file)])

    assert caught.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"cannot use {file}" in captured.err


def test_script_runs_from_the_root_of_the_repository(tmp_path: Path) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES)
    command = [sys.executable, "-m", "scripts.check_upstream_routes", str(file)]

    result = subprocess.run(
        command, cwd=_ROOT, capture_output=True, text=True, check=False
    )

    assert (result.returncode, result.stdout, result.stderr) == (
        0,
        "No differences.\n",
        "",
    )


_MP3_ROUTES = {
    ("GET", "/api/v1/audio/mp3"),
    ("POST", "/api/v1/audio/mp3"),
    ("DELETE", "/api/v1/audio/mp3/{name}"),
    ("POST", "/api/v1/audio/mp3/rename"),
}


def test_the_mp3_routes_of_the_package_are_compared() -> None:
    assert _MP3_ROUTES <= _OWN_ROUTES


def test_no_other_route_of_the_package_stands_for_the_rename_route() -> None:
    # The fixed segment "rename" is not the name of a file, so the route with
    # {name} does not make it known.
    rename = ("POST", "/api/v1/audio/mp3/rename")

    assert missing_from([rename], _OWN_ROUTES - {rename}) == [rename]


_FILES_ROUTES = {
    ("GET", "/api/v1/files"),
    ("POST", "/api/v1/files"),
    ("DELETE", "/api/v1/files"),
}


def test_the_files_routes_of_the_package_are_compared() -> None:
    assert _FILES_ROUTES <= _OWN_ROUTES


def test_the_files_routes_are_those_of_the_route_table() -> None:
    table = {
        (route.method, route.path)
        for route in ROUTES
        if route.feature in {"F45", "F46", "F47"}
    }

    assert table == _FILES_ROUTES


def test_an_openapi_file_without_the_files_routes_lists_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES - _FILES_ROUTES)

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 0\n"
        "Only in the package: 3\n"
        "  DELETE /api/v1/files\n"
        "  GET /api/v1/files\n"
        "  POST /api/v1/files\n"
    )


_STORED_FILES = {
    ("GET", "/ICONS/*"),
    ("GET", "/MELODIES/*"),
    ("GET", "/PALETTES/*"),
    ("GET", "/MP3/*"),
    ("GET", "/SCRIPTS/*"),
    ("GET", "/apploop.json"),
    ("GET", "/radio.json"),
}


def test_the_stored_file_routes_are_those_of_the_route_table() -> None:
    table = {(route.method, route.path) for route in ROUTES if route.feature == "F48"}

    assert table == _STORED_FILES
    assert _STORED_FILES <= _OWN_ROUTES


def test_an_openapi_file_without_the_stored_files_has_no_differences(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES - _STORED_FILES)

    assert main([str(file)]) == 0
    assert capsys.readouterr().out == "No differences.\n"


def test_an_openapi_file_with_the_stored_files_has_no_differences(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES)

    assert main([str(file)]) == 0
    assert capsys.readouterr().out == "No differences.\n"


def test_the_other_routes_are_still_compared_without_the_stored_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _openapi(tmp_path, _OWN_ROUTES - _STORED_FILES - {("GET", "/version")})

    assert main([str(file)]) == 1
    assert capsys.readouterr().out == (
        "Only in the OpenAPI file: 0\nOnly in the package: 1\n  GET /version\n"
    )
