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
def test_a_job_other_than_two_has_no_permission_but_to_read(name: str) -> None:
    for job_name, job in _load(name)["jobs"].items():
        if job_name not in ("publish", "github-release"):
            assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}


def test_only_the_github_release_job_may_write_the_contents() -> None:
    jobs = _load("release.yml")["jobs"]

    assert jobs["github-release"]["permissions"] == {"contents": "write"}
    assert "contents" not in jobs["publish"]["permissions"]
    for job in _load("ci.yml")["jobs"].values():
        assert "write" not in job.get("permissions", {}).values()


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


def test_ci_runs_the_unit_tests_on_windows() -> None:
    jobs = _load("ci.yml")["jobs"]
    windows = jobs["windows"]

    assert windows["name"] == "Windows, Python 3.14"
    assert windows["runs-on"] == "windows-latest"
    assert windows["timeout-minutes"] == 30
    assert "permissions" not in windows
    assert [s["run"] for s in _steps(windows) if "run" in s] == [
        "uv sync --locked",
        "uv run pytest --ignore=tests/integration --ignore=tests/hardware",
    ]
    assert _uses(windows) == _uses(jobs["gate"])
    checkout, setup_uv = (s for s in _steps(windows) if "uses" in s)
    assert checkout["with"] == {"persist-credentials": False}
    assert setup_uv["with"] == {"version": "0.13.10", "python-version": "3.14"}


def test_every_check_of_ci_is_listed_as_required_in_the_release_doc() -> None:
    doc = " ".join((_ROOT / "docs" / "releasing.md").read_text("utf-8").split())
    names = []
    for job in _load("ci.yml")["jobs"].values():
        name = job["name"]
        if "${{ matrix.python-version }}" in name:
            versions = job["strategy"]["matrix"]["python-version"]
            names += [name.replace("${{ matrix.python-version }}", v) for v in versions]
        else:
            names.append(name)

    assert names == [
        "Python 3.11",
        "Python 3.12",
        "Python 3.13",
        "Python 3.14",
        "Windows, Python 3.14",
        "awtrix-linux",
    ]
    for name in names:
        assert f"`{name}`" in doc, name


def test_the_release_jobs_need_each_other_in_a_chain() -> None:
    jobs = _load("release.yml")["jobs"]

    assert list(jobs) == ["check", "build", "publish", "github-release"]
    assert "needs" not in jobs["check"]
    assert jobs["build"]["needs"] == "check"
    assert jobs["publish"]["needs"] == "build"
    assert jobs["github-release"]["needs"] == "publish"


def test_the_release_is_published_only_for_a_pushed_tag() -> None:
    jobs = _load("release.yml")["jobs"]

    assert jobs["publish"]["if"] == (
        "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    )
    assert jobs["github-release"]["if"] == jobs["publish"]["if"]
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


def test_the_github_release_job_has_no_environment_and_no_cache() -> None:
    job = _load("release.yml")["jobs"]["github-release"]

    assert "environment" not in job
    assert "id-token" not in job["permissions"]
    for step in _steps(job):
        assert not step.get("uses", "").startswith(("actions/cache", "astral-sh/"))
        assert not [k for k in step.get("with", {}) if "cache" in k]


def test_the_github_release_job_uses_the_pins_of_the_other_jobs() -> None:
    jobs = _load("release.yml")["jobs"]
    release = jobs["github-release"]

    assert _uses(release) == [
        next(u for u in _uses(jobs["build"]) if u.startswith("actions/checkout@")),
        next(u for u in _uses(jobs["publish"]) if "download-artifact@" in u),
    ]
    steps = _steps(release)
    assert steps[0]["with"] == {"persist-credentials": False}
    (upload,) = [
        s["with"]
        for s in _steps(jobs["build"])
        if s.get("uses", "").startswith("actions/upload-artifact@")
    ]
    assert steps[1]["with"] == {"name": upload["name"], "path": upload["path"]}


def _release_step(name: str) -> dict[str, Any]:
    job = _load("release.yml")["jobs"]["github-release"]
    (step,) = [s for s in _steps(job) if s.get("name", "").startswith(name)]
    return step


def test_the_github_release_steps_are_in_order_and_pass_values_through_env() -> None:
    job = _load("release.yml")["jobs"]["github-release"]

    names = [s.get("name") or s["uses"].split("@")[0] for s in _steps(job)]

    assert names == [
        "actions/checkout",
        "actions/download-artifact",
        "Extract the release notes",
        "Create the release and upload the files",
    ]
    create = _release_step("Create")
    assert create["env"] == {
        "GH_TOKEN": "${{ github.token }}",
        "GH_REPO": "${{ github.repository }}",
        "TAG": "${{ github.ref_name }}",
    }
    assert _release_step("Extract")["env"] == {"TAG": "${{ github.ref_name }}"}


def _notes_code() -> str:
    match = re.search(
        r"<<'PY'\n(.*?)\nPY\s*$", _release_step("Extract")["run"], flags=re.DOTALL
    )
    assert match
    return match.group(1)


def _run_notes(tag: str, root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-c", _notes_code()],
        cwd=root,
        env={"TAG": tag, "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_notes_of_the_first_release_are_its_changelog_section(
    tmp_path: Path,
) -> None:
    (tmp_path / "CHANGELOG.md").write_bytes((_ROOT / "CHANGELOG.md").read_bytes())

    result = _run_notes("v0.1.0", tmp_path)

    assert result.returncode == 0, result.stderr
    notes = (tmp_path / "notes.md").read_text("utf-8")
    assert notes.startswith("This is the first release.")
    assert "### Added" in notes
    assert "## [" not in notes
    assert "[Unreleased]: " not in notes
    assert notes.endswith("\n")
    assert not notes.endswith("\n\n")


def test_the_notes_end_at_the_next_section(tmp_path: Path) -> None:
    (tmp_path / "CHANGELOG.md").write_text(
        "## [Unreleased]\n\nNew.\n\n## [0.2.0rc1] - 2027-01-01\n\nBody.\n\n"
        "### Fixed\n\n- A fix.\n\n## [0.1.0] - 2026-12-06\n\nOld.\n",
        encoding="utf-8",
    )

    result = _run_notes("v0.2.0rc1", tmp_path)

    assert result.returncode == 0, result.stderr
    notes = (tmp_path / "notes.md").read_text("utf-8")
    assert notes == "Body.\n\n### Fixed\n\n- A fix.\n"


def test_the_notes_heading_matches_the_version_literally(tmp_path: Path) -> None:
    # An unescaped dot would match any character, so 0.1.0 would find 0X1X0.
    (tmp_path / "CHANGELOG.md").write_text(
        "## [0X1X0] - 2026-12-06\n\nWrong.\n", encoding="utf-8"
    )

    result = _run_notes("v0.1.0", tmp_path)

    assert result.returncode == 1
    assert not (tmp_path / "notes.md").exists()


@pytest.mark.parametrize("tag", ["v0.3.0", "v0.1", "v0.1.0rc1", "v1.1.0"])
def test_the_notes_fail_for_a_version_without_a_section(
    tag: str, tmp_path: Path
) -> None:
    (tmp_path / "CHANGELOG.md").write_text(
        "## [0.1.0] - 2026-12-06\n\nText.\n", encoding="utf-8"
    )

    result = _run_notes(tag, tmp_path)

    assert result.returncode == 1
    assert "no notes" in result.stderr
    assert not (tmp_path / "notes.md").exists()


def test_the_notes_fail_for_a_section_that_is_empty(tmp_path: Path) -> None:
    (tmp_path / "CHANGELOG.md").write_text(
        "## [0.2.0] - 2027-01-01\n\n## [0.1.0] - 2026-12-06\n\nText.\n",
        encoding="utf-8",
    )

    result = _run_notes("v0.2.0", tmp_path)

    assert result.returncode == 1
    assert not (tmp_path / "notes.md").exists()


# The step runs in bash on ubuntu-latest. On Windows, `bash` can be the launcher
# of WSL, and the fake `gh` and the PATH with colons are made for Linux.
_bash = pytest.mark.skipif(
    sys.platform == "win32", reason="the release step runs in bash on Linux"
)

_FAKE_GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$GH_LOG"
printf '%s\\n' "$#" >> "$GH_ARGC"
case "$1 $2" in
"release view") [ -n "$GH_EXISTS" ]; exit $? ;;
"release create") [ -z "$GH_FAIL_CREATE" ]; exit $? ;;
"release upload") [ -z "$GH_FAIL_UPLOAD" ]; exit $? ;;
esac
exit 0
"""


def _run_create(
    tag: str, tmp_path: Path, **flags: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gh"
    fake.write_text(_FAKE_GH, encoding="utf-8")
    fake.chmod(0o755)
    log = tmp_path / "gh.log"
    env = {
        "TAG": tag,
        "GH_LOG": str(log),
        "GH_ARGC": str(tmp_path / "argc.log"),
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.update(flags)
    result = subprocess.run(
        ["bash", "-e", "-c", _release_step("Create")["run"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    lines = log.read_text("utf-8").splitlines() if log.exists() else []
    return result, lines


_CREATE = (
    "release create {tag} --title awtrixng {version} --notes-file notes.md --verify-tag"
)


@_bash
def test_the_release_is_created_without_files_and_then_the_files_are_uploaded(
    tmp_path: Path,
) -> None:
    result, calls = _run_create("v0.2.0", tmp_path)

    assert result.returncode == 0, result.stderr
    assert calls == [
        "release view v0.2.0",
        _CREATE.format(tag="v0.2.0", version="0.2.0"),
        "release upload v0.2.0 dist/* --clobber",
    ]


@_bash
@pytest.mark.parametrize(
    "version", ["0.2.0rc1", "0.2.0.dev1", "0.2.0.dev0", "0.2.0a1", "0.2.0b2"]
)
def test_a_pre_release_version_is_a_prerelease(version: str, tmp_path: Path) -> None:
    result, calls = _run_create(f"v{version}", tmp_path)

    assert result.returncode == 0, result.stderr
    assert calls[1] == _CREATE.format(tag=f"v{version}", version=version) + (
        " --prerelease"
    )


@_bash
@pytest.mark.parametrize("version", ["0.2.0", "0.2.0.post1", "1.0.0", "0.10.3"])
def test_a_final_or_post_release_version_is_no_prerelease(
    version: str, tmp_path: Path
) -> None:
    result, calls = _run_create(f"v{version}", tmp_path)

    assert result.returncode == 0, result.stderr
    assert calls[1] == _CREATE.format(tag=f"v{version}", version=version)


@_bash
def test_an_existing_release_is_not_created_again_but_gets_its_files(
    tmp_path: Path,
) -> None:
    result, calls = _run_create("v0.1.0", tmp_path, GH_EXISTS="1")

    assert result.returncode == 0, result.stderr
    assert calls == ["release view v0.1.0", "release upload v0.1.0 dist/* --clobber"]
    assert "exists already" in result.stdout


@_bash
def test_a_failed_upload_fails_the_run(tmp_path: Path) -> None:
    result, calls = _run_create("v0.2.0", tmp_path, GH_FAIL_UPLOAD="1")

    assert result.returncode != 0
    assert calls[-1].startswith("release upload")


@_bash
def test_a_failed_view_leads_to_a_create_that_fails_loudly(tmp_path: Path) -> None:
    # `gh release view` fails for a missing release and for an error alike. The
    # create that follows then fails too, and nothing is uploaded.
    result, calls = _run_create("v0.2.0", tmp_path, GH_FAIL_CREATE="1")

    assert result.returncode != 0
    assert [c.split()[1] for c in calls] == ["view", "create"]


@_bash
def test_the_tag_is_quoted_in_every_gh_call(tmp_path: Path) -> None:
    tag = "v0.2.0 --draft"

    result, calls = _run_create(tag, tmp_path)

    assert result.returncode == 0, result.stderr
    argc = (tmp_path / "argc.log").read_text("utf-8").split()
    # view: 3 words, create: 8 words, upload: 5 words. A split tag would add one.
    assert argc == ["3", "8", "5"], calls


def test_the_errors_of_gh_release_view_reach_the_log() -> None:
    run = _release_step("Create")["run"]

    assert "gh release view" in run
    assert "2>" not in run
    assert "&>" not in run


def test_the_release_is_made_by_the_gh_cli_and_not_by_another_action() -> None:
    run = _release_step("Create")["run"]

    assert "gh release create" in run
    assert "--verify-tag" in run
    assert "--notes-file notes.md" in run
    assert "gh release upload" in run
    assert "--clobber" in run


def test_dependabot_updates_the_actions_and_uv() -> None:
    document = yaml.safe_load((_ROOT / ".github" / "dependabot.yml").read_text("utf-8"))

    assert document["version"] == 2
    updates = {u["package-ecosystem"]: u for u in document["updates"]}
    assert set(updates) == {"github-actions", "uv"}
    prefixes = {"github-actions": "ci", "uv": "chore"}
    for ecosystem, update in updates.items():
        assert update["directory"] == "/"
        assert update["target-branch"] == "development"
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
