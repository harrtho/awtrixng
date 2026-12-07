# Releasing

This page is the checklist of the owner for a release. An agent never tags,
pushes or publishes, and nothing here has been run yet: the release workflow, the
changed CI workflow and the Dependabot configuration were written without a remote
and are checked by tests that read the files only.

## One-time setup

1. Create the repository `https://github.com/harrtho/awtrixng` and set it as the
   remote of this clone. Push `main` and `development`.
2. Pin the two actions that carry the placeholder `TODO-OWNER-SHA`, see the list
   below.
3. In the repository settings, create the environment `pypi` and name yourself as
   a required reviewer. The publish job waits for your approval there. Add a
   deployment tag rule `v*` to the environment, so that only a tag that starts
   with `v` can deploy to it. The option to prevent self-review is off by default:
   then you may approve your own run, which is what a single maintainer needs. Turn
   it on only if a second person can approve.
4. On PyPI, add a trusted publisher for the project `awtrixng`, as a pending
   publisher if the project does not exist yet. The fields must match exactly, or
   the publish fails with an answer that does not say which one is wrong:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `awtrixng` |
   | Owner | `harrtho` |
   | Repository name | `awtrixng` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

5. Enable Dependabot version updates and alerts for the repository. Its
   configuration is `.github/dependabot.yml`. It has no groups: each dependency
   gets its own pull request and commit, titled `ci: Bump ...` for an action and
   `chore: Bump ...` for a dependency of uv. The pull requests aim at `main`.

## Actions to pin

The release workflow uses two actions of which no commit could be checked when it
was written. Each is marked `TODO-OWNER-SHA` with the version that was meant. For
each, open the release of that version in the repository of the action, copy the
full 40-character SHA of its commit, and replace the placeholder, so that the line
reads like those in `ci.yml`: the SHA, then the version as a comment.

| File | Action | Version in the comment |
| --- | --- | --- |
| `.github/workflows/release.yml` | `actions/upload-artifact` | `v4` |
| `.github/workflows/release.yml` | `actions/download-artifact` | `v4` |

The release workflow does not run at all while `TODO-OWNER-SHA` is in it, as
GitHub refuses a workflow with such a `uses:` line, so pin the two actions before
the dry run.

A test fails for any other `uses:` line that is not pinned to a SHA, and it
allows the placeholder only for these two actions. After pinning, remove the
`TODO-OWNER-SHA` comment lines above them. The test then still passes, and the
table above may be emptied.

## Keeping uv in step

Dependabot updates the `uses:` lines of the workflows and the dependencies of
`uv.lock`. Each dependency gets its own pull request and commit, titled
`ci: Bump ...` or `chore: Bump ...`, aimed at `main`. It does not change the
`version` input of the `setup-uv` steps in `ci.yml` and `release.yml`, nor the
bound of `uv_build` in `pyproject.toml`. Change all of them by hand, in one
commit. A test fails if they differ.

## Merging dependency updates

To keep the history of `main` linear, set this up once:

- In the repository settings under General, Pull Requests, untick merge commits
  and squash merging, and keep rebase merging.
- Add a branch ruleset for `main` with "Require linear history" and the required
  status checks.

GitHub's "Rebase and merge" makes new commits with new hashes. The history stays
linear, but it is not a true fast-forward. A true fast-forward needs the command
line:

```sh
git fetch
git merge --ff-only origin/<branch>
git push
```

## Before tagging

Run these on the commit that you will tag, in this order.

1. The full gate:

   ```sh
   uv run ruff check
   uv run ruff format --check
   uv run mypy
   uv run pytest
   uv build
   uv run python -m scripts.check_dist dist
   ```

2. The integration tests against `awtrix-linux`: `tests/integration/run.sh`.
3. Set the variables of the clocks as the README describes under Hardware tests,
   and run the hardware tests on both clocks, first reading only, then with
   changes:

   ```sh
   uv run pytest tests/hardware --hardware
   uv run pytest tests/hardware --hardware --hardware-writes
   ```

   Do it with someone looking at the clocks, with `-s` to see the lines that start
   with `LOOK:`. The tests passed on the owner's TC001 and TC002 on 2026-12-07,
   so a first failure may be a wrong expectation or a change since. Put what you
   find in `docs/platforms.md` and fix the test or the library before you go on.
4. The example of section 3.3 of the specification, on the TC001 and on the
   TC002. It is one of the hardware tests, and it is sent without its sound. It
   was seen on the TC001 and the TC002 on 2026-12-07.
5. Set the date of the release in the heading `## [0.1.0] - YYYY-MM-DD` of
   `CHANGELOG.md`, as `2026-12-31` for example. On a tag, the release workflow
   fails unless that heading has a date of the form `YYYY-MM-DD` with digits. On a
   manual run the placeholder passes, so the dry run does not catch a missing
   date: look at the heading yourself.
6. Run the release workflow by hand once (Actions, Release, Run workflow) on the
   branch, after the actions are pinned. It builds and tests and never publishes.
   Fix what fails.

### Hardware checks that are still open

Each needs the clock named in brackets, and a person who looks at it.

- The screen picture matches what was sent, for a text, a drawing and a progress
  bar (both).
- The look of the mood light with a `kelvin` (both).
- Which of the mood light, a notification and an app covers the others (both).
- The overlay picture, `blend` and the priority of the overlay of an app over the
  global one (both).
- Indicators with `blink_ms` and `fade_ms` both above 0 (both).
- The answer of `display.screen()` while the display is switched off (both).
  Switching it off and on was seen on the TC001 and the TC002 on 2026-12-07.
- The frame of a pushed app with `lifetime_expiry` set to `"mark"`, and whether
  `lifetime_expiry` does anything without a lifetime (both).
- What `hold`, `stack` and `wakeup` do, and whether pushed apps are lost by a
  restart (both).
- The limit of 50 pushed apps and the answer 507 beyond it (both).
- The sound, as far as the capabilities say that the clock has audio. It can be
  loud, and no test plays one (both).
- The knob and the brightness that it sets (TC002).
- The grid of 26 by 8 for drawing with `enlargeApps` on (TC002).
- A body between 8192 bytes and 2 MiB: the TC002 should take it (TC002), and the
  client refuses it for the TC001 without sending it (TC001).

Write the results into the sections of the TC001 and the TC002 in
`docs/platforms.md`.

## Release

1. Check that `project.version` in `pyproject.toml` is the version to release and
   that the working tree is clean.
2. Create a signed tag and push it. Only you do this:

   ```sh
   git tag -s v0.1.0
   git push origin v0.1.0
   ```

3. Open the run of the Release workflow. Approve the environment `pypi` when the
   publish job waits for it.
4. Look at the page of the project on PyPI: the readme renders, the links work,
   the classifiers and the license are right.
5. In a clean environment, install the release and import it:

   ```sh
   python -m venv /tmp/awtrixng-check
   /tmp/awtrixng-check/bin/pip install awtrixng==0.1.0
   /tmp/awtrixng-check/bin/python -I -c "import awtrixng; print(awtrixng.__version__)"
   ```

## If a release is wrong

Do not delete it from PyPI. Yank it there, which keeps the version but stops
installers from choosing it, and fix the fault forward as version 0.1.1.

A failed run publishes nothing. If the check or the build fails, fix the cause,
delete the tag on the remote and in the clone, and tag again; no file reached PyPI
yet. Do not re-tag once the publish job has run.

## After a release

Bump `project.version` to the next version, add an empty `## [Unreleased]` section
above the released one in `CHANGELOG.md` if it is not there, and update the
compare links at its end.
