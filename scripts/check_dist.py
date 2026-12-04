"""Check the built wheel and source distribution before they are published.

Run it from the root of the repository after ``uv build``:

    uv run python -m scripts.check_dist dist

It reads the one wheel and the one source distribution in the folder and
compares their metadata with ``pyproject.toml`` and ``README.md``. It also
checks what the files hold: the marker of the typed package, the license, and
that no test and no Dockerfile are shipped. It lists every problem it finds. The
exit status is 0 if there are none, 1 if there are some and 2 if the folder or
the files of the project cannot be used.
"""

import argparse
import sys
import tarfile
import tomllib
import zipfile
from collections.abc import Mapping, Sequence
from email.message import Message
from email.parser import Parser
from pathlib import Path
from typing import Any, Final

_ROOT: Final = Path(__file__).parent.parent
# What must not be shipped, as a part of a path in an archive.
_FORBIDDEN_DIRECTORIES: Final = ("tests",)
_FORBIDDEN_FILES: Final = ("Dockerfile",)


def _metadata(text: str) -> Message:
    return Parser().parsestr(text)


def _check_metadata(
    where: str, message: Message, project: Mapping[str, Any], readme: str
) -> list[str]:
    """Return the differences between a metadata file and ``[project]``."""
    problems = []

    def differs(field: str, expected: object) -> None:
        if message.get(field) != expected:
            problems.append(
                f"{where}: {field} is {message.get(field)!r}, expected {expected!r}"
            )

    differs("Name", project["name"])
    differs("Version", project["version"])
    differs("Requires-Python", project["requires-python"])
    differs("License-Expression", project["license"])
    if message.get_all("License-File") != project["license-files"]:
        problems.append(f"{where}: License-File does not list the license files")
    expected_classifiers = set(project["classifiers"])
    found_classifiers = set(message.get_all("Classifier") or [])
    for missing in sorted(expected_classifiers - found_classifiers):
        problems.append(f"{where}: the classifier {missing!r} is missing")
    for extra in sorted(found_classifiers - expected_classifiers):
        problems.append(f"{where}: the classifier {extra!r} is not in pyproject.toml")
    urls = {f"{name}, {address}" for name, address in project.get("urls", {}).items()}
    found_urls = set(message.get_all("Project-URL") or [])
    for missing in sorted(urls - found_urls):
        problems.append(f"{where}: the project URL {missing!r} is missing")
    if not urls:
        problems.append(f"{where}: pyproject.toml has no project URLs")
    if message.get("Keywords") != ",".join(project.get("keywords", [])):
        problems.append(f"{where}: the keywords differ from pyproject.toml")
    differs("Description-Content-Type", "text/markdown")
    if str(message.get_payload()).strip() != readme.strip():
        problems.append(f"{where}: the long description is not the readme")
    return problems


def _forbidden(names: Sequence[str]) -> list[str]:
    """Return the names of an archive that must not be shipped."""
    found = []
    for name in names:
        parts = name.split("/")
        if any(part in _FORBIDDEN_DIRECTORIES for part in parts[:-1]) or (
            parts[-1] in _FORBIDDEN_FILES
        ):
            found.append(name)
    return found


def _check_wheel(path: Path, project: Mapping[str, Any], readme: str) -> list[str]:
    where = path.name
    with zipfile.ZipFile(path) as wheel:
        names = wheel.namelist()
        info = f"{project['name']}-{project['version']}.dist-info"
        problems = [
            f"{where}: {name} must not be in the wheel" for name in _forbidden(names)
        ]
        if f"{project['name']}/py.typed" not in names:
            problems.append(f"{where}: py.typed is missing")
        for license_file in project["license-files"]:
            if f"{info}/licenses/{license_file}" not in names:
                problems.append(f"{where}: {license_file} is not in the wheel")
        if f"{info}/METADATA" not in names:
            return [*problems, f"{where}: there is no METADATA file"]
        text = wheel.read(f"{info}/METADATA").decode("utf-8")
    return [*problems, *_check_metadata(where, _metadata(text), project, readme)]


def _check_sdist(path: Path, project: Mapping[str, Any], readme: str) -> list[str]:
    where = path.name
    root = f"{project['name']}-{project['version']}"
    with tarfile.open(path, "r:gz") as sdist:
        names = sdist.getnames()
        problems = [
            f"{where}: {name} must not be in the source distribution"
            for name in _forbidden(names)
        ]
        required = [
            "PKG-INFO",
            "pyproject.toml",
            "README.md",
            f"src/{project['name']}/py.typed",
            *project["license-files"],
        ]
        for name in required:
            if f"{root}/{name}" not in names:
                problems.append(f"{where}: {name} is missing")
        member = (
            sdist.extractfile(f"{root}/PKG-INFO")
            if f"{root}/PKG-INFO" in names
            else None
        )
        if member is None:
            return problems
        text = member.read().decode("utf-8")
    return [*problems, *_check_metadata(where, _metadata(text), project, readme)]


def _only(directory: Path, pattern: str) -> Path:
    found = sorted(directory.glob(pattern))
    if len(found) != 1:
        raise ValueError(f"expected one {pattern} in {directory}, found {len(found)}")
    return found[0]


def check_dist(directory: Path, project: Mapping[str, Any], readme: str) -> list[str]:
    """Return the problems of the wheel and the sdist in a folder.

    ``project`` is the ``[project]`` table of ``pyproject.toml`` and ``readme``
    the text of the readme. A folder without exactly one wheel and one sdist
    raises ``ValueError``.
    """
    wheel = _only(directory, "*.whl")
    sdist = _only(directory, "*.tar.gz")
    return [
        *_check_wheel(wheel, project, readme),
        *_check_sdist(sdist, project, readme),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the script and return its exit status."""
    parser = argparse.ArgumentParser(description="Check a built wheel and sdist.")
    parser.add_argument("directory", type=Path, help="the folder that uv build wrote")
    arguments = parser.parse_args(argv)
    try:
        project = tomllib.loads((_ROOT / "pyproject.toml").read_text("utf-8"))[
            "project"
        ]
        readme = (_ROOT / project["readme"]).read_text("utf-8")
        problems = check_dist(arguments.directory, project, readme)
    except (
        OSError,
        ValueError,
        KeyError,
        tarfile.TarError,
        zipfile.BadZipFile,
    ) as error:
        print(f"cannot check: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
