"""Static tests of the workflows and of the Dependabot configuration.

The workflows were never run. These tests read the files and check what must hold
for them, as no workflow linter is used.
"""

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, Final

import pytest
import yaml  # type: ignore[import-untyped]

_ROOT: Final = Path(__file__).parent.parent
_WORKFLOWS: Final = _ROOT / ".github" / "workflows"
_NAMES: Final = ("ci.yml", "release.yml")

# The only actions that may carry a placeholder instead of a SHA, until the owner
# has pinned them. docs/releasing.md lists them.
_PLACEHOLDERS: Final = frozenset(
    {"actions/upload-artifact", "actions/download-artifact"}
)
_PINNED: Final = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+)*$")
_PLACEHOLDER: Final = re.compile(r"^([\w.-]+/[\w.-]+)@TODO-OWNER-SHA # v\d+(\.\d+)*$")


def _load(name: str) -> dict[str, Any]:
    document = yaml.safe_load((_WORKFLOWS / name).read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def _triggers(document: dict[Any, Any]) -> dict[str, Any]:
    # YAML 1.1 reads the key `on` as True.
    triggers = document.get("on", document.get(True))
    assert isinstance(triggers, dict)
    return triggers


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    return list(job["steps"])


def _uses(job: dict[str, Any]) -> list[str]:
    return [step["uses"] for step in _steps(job) if "uses" in step]


def _all_steps(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for job in document["jobs"].values() for step in _steps(job)]


def _setup_uv_versions() -> dict[str, set[str]]:
    versions: dict[str, set[str]] = {}
    for name in _NAMES:
        for step in _all_steps(_load(name)):
            if step.get("uses", "").startswith("astral-sh/setup-uv@"):
                versions.setdefault(name, set()).add(step["with"]["version"])
    return versions


@pytest.mark.parametrize("name", _NAMES)
def test_every_action_is_pinned_to_a_sha_or_marked(name: str) -> None:
    lines = [
        line.split("uses:", 1)[1].strip()
        for line in (_WORKFLOWS / name).read_text("utf-8").splitlines()
        if re.match(r"^\s*(- )?uses:", line)
    ]

    assert lines
    for line in lines:
        if _PINNED.match(line):
            continue
        marked = _PLACEHOLDER.match(line)
        assert marked, line
        assert marked.group(1) in _PLACEHOLDERS, line


def test_the_placeholders_are_in_the_release_workflow_only() -> None:
    assert "TODO-OWNER-SHA" not in (_WORKFLOWS / "ci.yml").read_text("utf-8")


def test_the_placeholders_are_listed_in_the_release_doc() -> None:
    doc = (_ROOT / "docs" / "releasing.md").read_text("utf-8")
    text = (_WORKFLOWS / "release.yml").read_text("utf-8")

    used = {m.group(1) for m in re.finditer(r"(\S+)@TODO-OWNER-SHA", text)}

    assert used <= _PLACEHOLDERS
    for action in used:
        assert action in doc


@pytest.mark.parametrize("name", _NAMES)
def test_the_top_level_permissions_are_read_only(name: str) -> None:
    assert _load(name)["permissions"] == {"contents": "read"}


@pytest.mark.parametrize("name", _NAMES)
def test_the_id_token_is_given_to_the_publish_job_only(name: str) -> None:
    for job_name, job in _load(name)["jobs"].items():
        permissions = job.get("permissions", {})
        if job_name == "publish":
            assert permissions == {"id-token": "write"}
        else:
            assert "id-token" not in permissions


@pytest.mark.parametrize("name", _NAMES)
def test_a_job_other_than_publish_has_no_permission_but_to_read(name: str) -> None:
    for job_name, job in _load(name)["jobs"].items():
        if job_name != "publish":
            assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}


@pytest.mark.parametrize("name", _NAMES)
def test_no_command_holds_an_expression(name: str) -> None:
    # A value that a run step needs goes through `env`, as an expression in the
    # script can inject code, for example from a branch name.
    for step in _all_steps(_load(name)):
        assert "${{" not in step.get("run", ""), step["run"]


def test_the_artifact_is_downloaded_under_the_name_and_path_it_was_uploaded() -> None:
    jobs = _load("release.yml")["jobs"]
    (upload,) = [
        s["with"]
        for s in _steps(jobs["build"])
        if s.get("uses", "").startswith("actions/upload-artifact@")
    ]
    (download,) = [
        s["with"]
        for s in _steps(jobs["publish"])
        if s.get("uses", "").startswith("actions/download-artifact@")
    ]

    assert upload["name"] == download["name"]
    assert upload["path"] == download["path"]


def test_the_publish_job_has_an_environment_and_no_checkout_or_cache() -> None:
    publish = _load("release.yml")["jobs"]["publish"]

    assert publish["environment"] == "pypi"
    assert not [u for u in _uses(publish) if u.startswith("actions/checkout@")]
    assert not [s for s in _steps(publish) if s.get("run", "").startswith("uv sync")]
    for step in _steps(publish):
        options = step.get("with", {})
        assert "cache" not in options
        if step.get("uses", "").startswith("astral-sh/setup-uv@"):
            assert options["enable-cache"] is False
        assert not [k for k in options if "cache" in k and k != "enable-cache"]


def test_the_publish_job_publishes_with_trusted_publishing() -> None:
    publish = _load("release.yml")["jobs"]["publish"]

    commands = [s["run"] for s in _steps(publish) if "run" in s]

    assert commands == ["uv publish --trusted-publishing always dist/*"]


def test_the_release_workflow_holds_no_secret_and_no_token() -> None:
    text = (_WORKFLOWS / "release.yml").read_text("utf-8")

    assert "secrets." not in text
    assert "password" not in text.lower()
    assert "GITHUB_TOKEN" not in text


@pytest.mark.parametrize("name", _NAMES)
def test_no_workflow_uses_pull_request_target(name: str) -> None:
    assert "pull_request_target" not in _triggers(_load(name))
    assert "pull_request_target" not in (_WORKFLOWS / name).read_text("utf-8")


def test_the_triggers_of_the_release_are_a_tag_and_a_manual_run() -> None:
    triggers = _triggers(_load("release.yml"))

    assert set(triggers) == {"push", "workflow_dispatch"}
    assert triggers["push"] == {"tags": ["v*"]}


def test_the_triggers_of_ci_are_a_push_to_two_branches_and_pull_requests() -> None:
    triggers = _triggers(_load("ci.yml"))

    assert set(triggers) == {"push", "pull_request"}
    assert triggers["push"] == {"branches": ["main", "development"]}


def test_ci_cancels_only_runs_of_pull_requests() -> None:
    concurrency = _load("ci.yml")["concurrency"]

    assert concurrency["group"] == "ci-${{ github.workflow }}-${{ github.ref }}"
    assert concurrency["cancel-in-progress"] == (
        "${{ github.event_name == 'pull_request' }}"
    )


def test_the_release_never_cancels_a_run_and_a_ref_has_its_own_group() -> None:
    assert _load("release.yml")["concurrency"] == {
        "group": "release-${{ github.ref }}",
        "cancel-in-progress": False,
    }


def test_the_cache_of_the_build_is_written_on_a_push_only() -> None:
    steps = _all_steps(_load("ci.yml"))
    builds = [s for s in steps if s.get("uses", "").startswith("docker/build-push")]

    assert len(builds) == 1
    cache_to = builds[0]["with"]["cache-to"]
    assert cache_to.startswith("${{ github.event_name == 'push' && 'type=gha,")
    assert cache_to.endswith(" || '' }}")


def test_ci_checks_the_distributions_and_smoke_tests_the_wheel() -> None:
    gate = _load("ci.yml")["jobs"]["gate"]
    commands = [s["run"] for s in _steps(gate) if "run" in s]

    build = commands.index("uv build")
    assert commands[build + 1] == "uv run python -m scripts.check_dist dist"
    smoke = commands[build + 2]
    assert "--no-project" in smoke
    assert "--isolated" in smoke
    assert "dist/*.whl" in smoke
    assert "python -I" in smoke


def test_the_release_jobs_need_each_other_in_a_chain() -> None:
    jobs = _load("release.yml")["jobs"]

    assert list(jobs) == ["check", "build", "publish"]
    assert "needs" not in jobs["check"]
    assert jobs["build"]["needs"] == "check"
    assert jobs["publish"]["needs"] == "build"


def test_the_release_is_published_only_for_a_pushed_tag() -> None:
    jobs = _load("release.yml")["jobs"]

    assert jobs["publish"]["if"] == (
        "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    )
    assert "if" not in jobs["check"]
    assert "if" not in jobs["build"]


def test_the_release_checks_on_the_lowest_and_the_highest_python() -> None:
    check = _load("release.yml")["jobs"]["check"]

    assert check["strategy"]["matrix"]["python-version"] == ["3.11", "3.14"]
    commands = [s["run"] for s in _steps(check) if "run" in s]
    for command in (
        "uv run ruff check",
        "uv run ruff format --check",
        "uv run mypy",
        "uv run pytest",
    ):
        assert command in commands


def test_the_release_build_checks_smoke_tests_and_uploads() -> None:
    build = _load("release.yml")["jobs"]["build"]
    commands = [s["run"] for s in _steps(build) if "run" in s]

    assert commands[1:3] == [
        "uv build",
        "uv run python -m scripts.check_dist dist",
    ]
    assert "--isolated" in commands[3]
    upload = [u for u in _uses(build) if u.startswith("actions/upload-artifact@")]
    assert len(upload) == 1


def test_no_release_step_uses_a_cache() -> None:
    for step in _all_steps(_load("release.yml")):
        if step.get("uses", "").startswith("astral-sh/setup-uv@"):
            assert step["with"]["enable-cache"] is False
        assert not step.get("uses", "").startswith("actions/cache")


def test_dependabot_updates_the_actions_and_uv() -> None:
    document = yaml.safe_load((_ROOT / ".github" / "dependabot.yml").read_text("utf-8"))

    assert document["version"] == 2
    updates = {u["package-ecosystem"]: u for u in document["updates"]}
    assert set(updates) == {"github-actions", "uv"}
    prefixes = {"github-actions": "ci", "uv": "chore"}
    for ecosystem, update in updates.items():
        assert update["directory"] == "/"
        assert update["target-branch"] == "main"
        assert update["schedule"] == {"interval": "weekly"}
        assert "groups" not in update
        assert update["commit-message"] == {"prefix": prefixes[ecosystem]}


def test_setup_uv_has_one_version_in_all_workflows() -> None:
    versions = _setup_uv_versions()

    assert set(versions) == set(_NAMES)
    assert len({v for found in versions.values() for v in found}) == 1


def test_the_uv_version_of_the_workflows_is_the_bound_of_uv_build() -> None:
    (version,) = {v for found in _setup_uv_versions().values() for v in found}
    pyproject = tomllib.loads((_ROOT / "pyproject.toml").read_text("utf-8"))
    (requirement,) = pyproject["build-system"]["requires"]
    match = re.fullmatch(r"uv_build>=([\d.]+),<([\d.]+)", requirement)

    assert match
    lower, upper = match.groups()
    assert version == lower
    major, minor, _ = (int(part) for part in version.split("."))
    assert upper == f"{major}.{minor + 1}"


def _check_step_code() -> str:
    check = _load("release.yml")["jobs"]["check"]
    (step,) = [
        s for s in _steps(check) if s.get("name", "").startswith("Check the tag")
    ]
    match = re.search(r"<<'PY'\n(.*?)\nPY\s*$", step["run"], flags=re.DOTALL)
    assert match
    return match.group(1)


def _run_check(
    ref_type: str, ref_name: str, root: Path
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-c", _check_step_code()],
        cwd=root,
        env={"REF_TYPE": ref_type, "REF_NAME": ref_name, "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=False,
    )


def _version() -> str:
    pyproject = tomllib.loads((_ROOT / "pyproject.toml").read_text("utf-8"))
    return str(pyproject["project"]["version"])


def _project(root: Path, heading: str) -> Path:
    (root / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    (root / "CHANGELOG.md").write_text(
        f"## [Unreleased]\n\n{heading}\n\nText.\n", encoding="utf-8"
    )
    return root


_DATED = "## [0.1.0] - 2026-12-31"
_PLACEHOLDER_HEADING = "## [0.1.0] - YYYY-MM-DD"


def test_the_release_check_accepts_the_tag_of_this_version(tmp_path: Path) -> None:
    result = _run_check("tag", "v0.1.0", _project(tmp_path, _DATED))

    assert result.returncode == 0, result.stderr


def test_the_release_check_refuses_the_placeholder_of_the_date_on_a_tag(
    tmp_path: Path,
) -> None:
    result = _run_check("tag", "v0.1.0", _project(tmp_path, _PLACEHOLDER_HEADING))

    assert result.returncode == 1
    assert "no section" in result.stderr


def test_the_release_check_accepts_the_placeholder_on_a_branch(tmp_path: Path) -> None:
    result = _run_check(
        "branch", "development", _project(tmp_path, _PLACEHOLDER_HEADING)
    )

    assert result.returncode == 0, result.stderr


def test_the_release_check_accepts_a_manual_run_on_a_branch(tmp_path: Path) -> None:
    result = _run_check("branch", "development", _project(tmp_path, _DATED))

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name", ["v9.9.9", "v0.1.0rc1", "v0.10.0", "refs/tags/v0.1.0", "0.1.0"]
)
def test_the_release_check_refuses_a_tag_that_is_not_the_version(
    name: str, tmp_path: Path
) -> None:
    result = _run_check("tag", name, _project(tmp_path, _DATED))

    assert result.returncode == 1
    assert name in result.stderr


def test_the_release_check_refuses_a_version_that_the_tag_extends(
    tmp_path: Path,
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0rc1"\n', encoding="utf-8"
    )
    (tmp_path / "CHANGELOG.md").write_text(_DATED + "\n", encoding="utf-8")

    result = _run_check("tag", "v0.1.0rc1", tmp_path)

    assert result.returncode == 1
    assert "no section" in result.stderr


def test_the_release_check_refuses_a_changelog_without_the_section(
    tmp_path: Path,
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    (tmp_path / "CHANGELOG.md").write_text(
        "## [Unreleased]\n\n## [0.0.9] - 2026-01-01\n", encoding="utf-8"
    )

    result = _run_check("tag", "v0.1.0", tmp_path)

    assert result.returncode == 1
    assert "no section" in result.stderr


def test_the_release_check_refuses_the_tag_of_a_development_version(
    tmp_path: Path,
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.2.0.dev0"\n', encoding="utf-8"
    )
    (tmp_path / "CHANGELOG.md").write_text(
        f"## [Unreleased]\n\n{_DATED}\n", encoding="utf-8"
    )

    result = _run_check("tag", "v0.2.0.dev0", tmp_path)

    assert result.returncode == 1
    assert "no section" in result.stderr


def _release_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def test_the_changelog_has_an_unreleased_section_above_the_latest_release() -> None:
    lines = (_ROOT / "CHANGELOG.md").read_text("utf-8").splitlines()
    headings = [line for line in lines if line.startswith("## [")]

    assert headings[0] == "## [Unreleased]"
    assert re.fullmatch(r"## \[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}", headings[1])


def test_the_changelog_has_the_section_of_this_version_below_an_unreleased_one() -> (
    None
):
    lines = (_ROOT / "CHANGELOG.md").read_text("utf-8").splitlines()
    headings = [line for line in lines if line.startswith("## [")]
    version = _version()

    assert headings[0] == "## [Unreleased]"
    match = re.fullmatch(r"(\d+\.\d+\.\d+)\.dev\d+", version)
    if match is None:
        assert headings[1].startswith(f"## [{version}] - ")
        return
    # Between releases the version is a development version. A tag needs the final
    # version and its dated section first, as docs/releasing.md says.
    latest = re.fullmatch(r"## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}", headings[1])
    assert latest
    assert _release_tuple(latest.group(1)) < _release_tuple(match.group(1))
