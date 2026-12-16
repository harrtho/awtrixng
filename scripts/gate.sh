#!/usr/bin/env bash
# Run the gate on committed trees, one commit at a time, outside the checkout.
#
#   scripts/gate.sh                 gate HEAD
#   scripts/gate.sh <commit>        gate one commit
#   scripts/gate.sh <base>..<tip>   gate every commit of the range, oldest first
#
# Each commit is exported with `git archive` into a temporary directory, so
# uncommitted changes in the working tree are never part of the result. The
# package is imported from that directory (checked), then ruff, ruff format,
# mypy and pytest (without tests/integration) run on it. `uv lock --check`
# runs on the last commit only. Output is one line per commit; a failing step
# prints its name and the tail of its output. Exit status is non-zero if any
# commit fails.
#
# test_version_is_the_project_version compares the version of the installed
# package (the .venv) with pyproject.toml of the exported commit. After a
# version bump, commits from before the bump fail that one test until the .venv
# matches them; run `uv sync` on that commit to check it alone.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
bin="$root/.venv/bin"
spec=${1:-HEAD}

if [[ $spec == *..* ]]; then
    commits=$(git -C "$root" rev-list --reverse --abbrev-commit "$spec")
else
    commits=$(git -C "$root" rev-parse --short "$spec")
fi
[[ -n $commits ]] || { echo "no commits in '$spec'" >&2; exit 2; }
last=$(tail -n 1 <<<"$commits")

work=$(mktemp -d "${TMPDIR:-/tmp}/awtrixng-gate.XXXXXX" | sed "s#//*#/#g")
trap 'rm -rf "$work"' EXIT

status=0
for c in $commits; do
    dir="$work/$c"
    mkdir -p "$dir"
    git -C "$root" archive "$c" | tar -x -C "$dir"
    subject=$(git -C "$root" log -1 --format=%s "$c")
    log="$work/$c.log"
    mark() { echo "$1" >"$work/$c.step"; }
    mark import
    # errexit is ignored inside a condition, so the subshell runs on its own.
    set +e
    (
        set -e
        cd "$dir"
        export PYTHONPATH="$dir/src"
        "$bin/python" -c "import awtrixng; assert awtrixng.__file__.startswith('$dir'), awtrixng.__file__"
        mark ruff;   "$bin/ruff" check . -q
        mark format; "$bin/ruff" format --check . -q
        mark mypy;   "$bin/mypy" src tests
        mark pytest; "$bin/python" -m pytest -q -p no:cacheprovider -rf \
                         --ignore=tests/integration
        if [[ $c == "$last" ]]; then
            mark lock; (cd "$dir" && uv lock --check)
        fi
    ) >"$log" 2>&1
    rc=$?
    set -e
    if [[ $rc -eq 0 ]]; then
        printf '%s OK    %s  (%s)\n' "$c" "$subject" "$(grep -E 'passed' "$log" | tail -n 1)"
    else
        status=1
        printf '%s FAIL  %s  (step: %s)\n' "$c" "$subject" "$(cat "$work/$c.step")"
        grep -E '^(FAILED|ERROR)' "$log" | head -n 20 || true
        tail -n 15 "$log"
    fi
done
exit "$status"
