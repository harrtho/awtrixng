"""Tests for the script that checks the built wheel and source distribution."""

import io
import tarfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts import check_dist
from scripts.check_dist import check_dist as check

_README = "# demo\n\nA package for tests.\n"
_PROJECT: dict[str, Any] = {
    "name": "demo",
    "version": "1.2.3",
    "requires-python": ">=3.11",
    "license": "MIT",
    "license-files": ["LICENSE"],
    "keywords": ["clock", "pixel"],
    "classifiers": ["Typing :: Typed", "Topic :: Home Automation"],
    "urls": {"Homepage": "https://example.test/demo"},
    "readme": "README.md",
}
_METADATA = (
    "Metadata-Version: 2.4\n"
    "Name: demo\n"
    "Version: 1.2.3\n"
    "Keywords: clock,pixel\n"
    "License-Expression: MIT\n"
    "License-File: LICENSE\n"
    "Classifier: Typing :: Typed\n"
    "Classifier: Topic :: Home Automation\n"
    "Requires-Python: >=3.11\n"
    "Project-URL: Homepage, https://example.test/demo\n"
    "Description-Content-Type: text/markdown\n"
    f"\n{_README}"
)


def _wheel(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path / "demo-1.2.3-py3-none-any.whl", "w") as wheel:
        for name, text in files.items():
            wheel.writestr(name, text)


def _sdist(path: Path, files: dict[str, str]) -> None:
    with tarfile.open(path / "demo-1.2.3.tar.gz", "w:gz") as sdist:
        for name, text in files.items():
            data = text.encode()
            member = tarfile.TarInfo(f"demo-1.2.3/{name}")
            member.size = len(data)
            sdist.addfile(member, io.BytesIO(data))


def _good_wheel() -> dict[str, str]:
    return {
        "demo/__init__.py": "",
        "demo/py.typed": "",
        "demo-1.2.3.dist-info/METADATA": _METADATA,
        "demo-1.2.3.dist-info/licenses/LICENSE": "MIT",
    }


def _good_sdist() -> dict[str, str]:
    return {
        "PKG-INFO": _METADATA,
        "pyproject.toml": "",
        "README.md": _README,
        "LICENSE": "MIT",
        "src/demo/__init__.py": "",
        "src/demo/py.typed": "",
    }


def _make(
    path: Path,
    wheel: Callable[[dict[str, str]], object] | None = None,
    sdist: Callable[[dict[str, str]], object] | None = None,
) -> Path:
    """Write a good wheel and sdist, after a change to the files of each."""
    wheel_files, sdist_files = _good_wheel(), _good_sdist()
    if wheel is not None:
        wheel(wheel_files)
    if sdist is not None:
        sdist(sdist_files)
    _wheel(path, wheel_files)
    _sdist(path, sdist_files)
    return path


def _problems(path: Path) -> list[str]:
    return check(path, _PROJECT, _README)


def test_good_distributions_have_no_problems(tmp_path: Path) -> None:
    assert _problems(_make(tmp_path)) == []


def test_wheel_without_py_typed(tmp_path: Path) -> None:
    _make(tmp_path, wheel=lambda files: files.pop("demo/py.typed"))

    assert _problems(tmp_path) == ["demo-1.2.3-py3-none-any.whl: py.typed is missing"]


def test_wheel_without_license(tmp_path: Path) -> None:
    _make(
        tmp_path,
        wheel=lambda files: files.pop("demo-1.2.3.dist-info/licenses/LICENSE"),
    )

    assert _problems(tmp_path) == [
        "demo-1.2.3-py3-none-any.whl: LICENSE is not in the wheel"
    ]


def test_wheel_without_metadata(tmp_path: Path) -> None:
    _make(tmp_path, wheel=lambda files: files.pop("demo-1.2.3.dist-info/METADATA"))

    assert _problems(tmp_path) == [
        "demo-1.2.3-py3-none-any.whl: there is no METADATA file"
    ]


def test_wheel_with_tests(tmp_path: Path) -> None:
    _make(tmp_path, wheel=lambda files: files.update({"tests/test_demo.py": ""}))

    assert _problems(tmp_path) == [
        "demo-1.2.3-py3-none-any.whl: tests/test_demo.py must not be in the wheel"
    ]


@pytest.mark.parametrize("name", ["tests/Dockerfile", "src/demo/tests/x.py"])
def test_sdist_with_tests_or_a_dockerfile(tmp_path: Path, name: str) -> None:
    _make(tmp_path, sdist=lambda files: files.update({name: ""}))

    assert _problems(tmp_path) == [
        f"demo-1.2.3.tar.gz: demo-1.2.3/{name} must not be in the source distribution"
    ]


@pytest.mark.parametrize("name", ["PKG-INFO", "README.md", "LICENSE", "pyproject.toml"])
def test_sdist_without_a_file(tmp_path: Path, name: str) -> None:
    _make(tmp_path, sdist=lambda files: files.pop(name))

    assert f"demo-1.2.3.tar.gz: {name} is missing" in _problems(tmp_path)


def test_sdist_without_py_typed(tmp_path: Path) -> None:
    _make(tmp_path, sdist=lambda files: files.pop("src/demo/py.typed"))

    assert _problems(tmp_path) == ["demo-1.2.3.tar.gz: src/demo/py.typed is missing"]


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("Version: 1.2.3", "Version: 1.2.4", "Version is '1.2.4', expected '1.2.3'"),
        ("Name: demo", "Name: other", "Name is 'other', expected 'demo'"),
        (
            "Requires-Python: >=3.11",
            "Requires-Python: >=3.10",
            "Requires-Python is '>=3.10', expected '>=3.11'",
        ),
        (
            "License-Expression: MIT",
            "License-Expression: GPL-3.0-only",
            "License-Expression is 'GPL-3.0-only', expected 'MIT'",
        ),
        (
            "License-File: LICENSE\n",
            "",
            "License-File does not list the license files",
        ),
        (
            "Classifier: Typing :: Typed\n",
            "",
            "the classifier 'Typing :: Typed' is missing",
        ),
        (
            "Classifier: Typing :: Typed\n",
            "Classifier: Typing :: Typed\nClassifier: Other :: Thing\n",
            "the classifier 'Other :: Thing' is not in pyproject.toml",
        ),
        (
            "Project-URL: Homepage, https://example.test/demo\n",
            "",
            "the project URL 'Homepage, https://example.test/demo' is missing",
        ),
        ("Keywords: clock,pixel", "Keywords: clock", "the keywords differ"),
        (
            "Description-Content-Type: text/markdown",
            "Description-Content-Type: text/plain",
            "Description-Content-Type is 'text/plain', expected 'text/markdown'",
        ),
        ("A package for tests.", "Another text.", "the long description is not"),
    ],
)
def test_metadata_that_differs_is_reported_for_both(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    assert old in _METADATA

    def change(files: dict[str, str]) -> None:
        for name in ("demo-1.2.3.dist-info/METADATA", "PKG-INFO"):
            if name in files:
                files[name] = files[name].replace(old, new)

    _make(tmp_path, wheel=change, sdist=change)

    problems = _problems(tmp_path)
    assert len(problems) == 2
    assert all(message in problem for problem in problems)
    assert problems[0].startswith("demo-1.2.3-py3-none-any.whl: ")
    assert problems[1].startswith("demo-1.2.3.tar.gz: ")


def test_a_project_without_urls_is_reported(tmp_path: Path) -> None:
    _make(tmp_path)

    problems = check(tmp_path, {**_PROJECT, "urls": {}}, _README)

    assert len(problems) == 2
    assert all(
        problem.endswith("pyproject.toml has no project URLs") for problem in problems
    )


@pytest.mark.parametrize("missing", ["wheel", "sdist"])
def test_a_folder_needs_one_wheel_and_one_sdist(tmp_path: Path, missing: str) -> None:
    _make(tmp_path)
    (
        tmp_path
        / ("demo-1.2.3-py3-none-any.whl" if missing == "wheel" else "demo-1.2.3.tar.gz")
    ).unlink()

    with pytest.raises(ValueError, match="expected one"):
        _problems(tmp_path)


def test_two_wheels_are_refused(tmp_path: Path) -> None:
    _make(tmp_path)
    (tmp_path / "demo-1.2.2-py3-none-any.whl").write_bytes(b"")

    with pytest.raises(ValueError, match=r"expected one \*\.whl .* found 2"):
        _problems(tmp_path)


def _project_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Make a project with this metadata, and a folder for its distributions."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "1.2.3"\n'
        'requires-python = ">=3.11"\n'
        'license = "MIT"\n'
        'license-files = ["LICENSE"]\n'
        'keywords = ["clock", "pixel"]\n'
        'classifiers = ["Typing :: Typed", "Topic :: Home Automation"]\n'
        'readme = "README.md"\n'
        "[project.urls]\n"
        'Homepage = "https://example.test/demo"\n',
        encoding="utf-8",
    )
    (root / "README.md").write_text(_README, encoding="utf-8")
    monkeypatch.setattr(check_dist, "_ROOT", root)
    folder = tmp_path / "dist"
    folder.mkdir()
    return folder


def test_main_exits_with_0_for_good_distributions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project_folder(tmp_path, monkeypatch)
    _make(folder)

    assert check_dist.main([str(folder)]) == 0
    assert capsys.readouterr().out == ""


def test_main_lists_problems_and_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project_folder(tmp_path, monkeypatch)
    _make(folder, wheel=lambda files: files.pop("demo/py.typed"))

    assert check_dist.main([str(folder)]) == 1
    assert capsys.readouterr().out == (
        "demo-1.2.3-py3-none-any.whl: py.typed is missing\n"
    )


def test_main_exits_with_2_for_an_empty_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project_folder(tmp_path, monkeypatch)

    assert check_dist.main([str(folder)]) == 2
    assert "cannot check: expected one *.whl" in capsys.readouterr().err


def test_main_exits_with_2_for_a_file_that_is_no_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project_folder(tmp_path, monkeypatch)
    (folder / "demo-1.2.3-py3-none-any.whl").write_bytes(b"no zip")
    (folder / "demo-1.2.3.tar.gz").write_bytes(b"no tar")

    assert check_dist.main([str(folder)]) == 2
    assert capsys.readouterr().err.startswith("cannot check: ")
