"""Compare the routes of the package with those of an OpenAPI file of the firmware.

Run it from the root of the repository, with ``docs/api/openapi.yaml`` of the
firmware release to compare with:

    uv run python -m scripts.check_upstream_routes path/to/openapi.yaml

It lists the routes that only the file has, and those that only
``tests/routes.py`` has. The names of path parameters do not count. The stored
files that the clock serves outside of its API are not compared. The exit
status is 0 if there are no differences, 1 if there are some and 2 if the file
cannot be used.
"""

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

import yaml  # type: ignore[import-untyped]

from tests.routes import ROUTES

# The keys of a path in an OpenAPI file that stand for an operation.
_METHODS: Final = frozenset(
    {"delete", "get", "head", "options", "patch", "post", "put", "trace"}
)
_PARAMETER: Final = re.compile(r"\{[^{}/]*\}")

# A method and a path, such as ("GET", "/api/v1/device").
Route = tuple[str, str]

# The stored files that the clock serves outside of its API (F48). An OpenAPI
# file does not describe them, so they are left out on both sides.
_STATIC_ROUTES: Final = frozenset(
    (route.method, route.path) for route in ROUTES if route.feature == "F48"
)


class _Loader(yaml.SafeLoader):  # type: ignore[misc]
    """A safe loader that rejects a mapping with the same key twice.

    The later key would hide the earlier one, and with it its routes.
    """

    def compose_mapping_node(self, anchor: str | None) -> yaml.MappingNode:
        # Checked as written, before merge keys add the keys of other mappings.
        node = super().compose_mapping_node(anchor)
        seen: set[tuple[str, str]] = set()
        for key, _ in node.value:
            if isinstance(key, yaml.ScalarNode):
                if (key.tag, key.value) in seen:
                    raise ValueError(f"the key {key.value!r} is there twice")
                seen.add((key.tag, key.value))
        return node


def upstream_routes(document: object) -> set[Route]:
    """Return the routes of a parsed OpenAPI file.

    A document that does not list its routes as expected raises ``ValueError``.
    """
    paths = document.get("paths") if isinstance(document, dict) else None
    if not isinstance(paths, dict) or not paths:
        raise ValueError("it has no paths")
    routes: set[Route] = set()
    for path, operations in paths.items():
        # A reference would hide the methods of a path.
        if not (
            isinstance(path, str)
            and isinstance(operations, dict)
            and "$ref" not in operations
        ):
            raise ValueError(f"the path {path!r} does not list its methods")
        routes |= {(key.upper(), path) for key in operations if key in _METHODS}
    return routes


def _without_names(route: Route) -> Route:
    method, path = route
    return method, _PARAMETER.sub("{}", path)


def missing_from(routes: Iterable[Route], others: Iterable[Route]) -> list[Route]:
    """Return the routes that are not among the others, ordered by path."""
    known = {_without_names(route) for route in others}
    return sorted(
        (route for route in routes if _without_names(route) not in known),
        key=lambda route: (route[1], route[0]),
    )


def _printable(text: str) -> str:
    """Return a text with escapes for all but printable ASCII characters."""
    return text.encode("unicode_escape").decode("ascii")


def _report(title: str, routes: Sequence[Route]) -> None:
    print(f"{title}: {len(routes)}")
    for method, path in routes:
        # The path comes from a file, which can hold line breaks, control
        # sequences of terminals and characters that cannot be printed.
        print(f"  {method} {_printable(path)}")


def main(arguments: Sequence[str] | None = None) -> int:
    """Compare the routes and return the exit status."""
    parser = argparse.ArgumentParser(
        description="Compare the routes of the package with an OpenAPI file."
    )
    parser.add_argument("openapi", type=Path, help="the openapi.yaml of the firmware")
    file: Path = parser.parse_args(arguments).openapi
    try:
        text = file.read_text(encoding="utf-8")
        upstream = upstream_routes(yaml.load(text, Loader=_Loader))
    except Exception as error:  # noqa: BLE001
        # A broken file can make the loader raise almost any error.
        # Exits with status 2.
        parser.error(f"cannot use {file}: {error}")
    package = {(route.method, route.path) for route in ROUTES} - _STATIC_ROUTES
    upstream -= _STATIC_ROUTES
    only_upstream = missing_from(upstream, package)
    only_package = missing_from(package, upstream)
    if not only_upstream and not only_package:
        print("No differences.")
        return 0
    _report("Only in the OpenAPI file", only_upstream)
    _report("Only in the package", only_package)
    return 1


if __name__ == "__main__":
    sys.exit(main())
