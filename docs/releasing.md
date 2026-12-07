# Releasing

This page is the checklist of the owner for a release. An agent never tags,
pushes or publishes. The one-time setup below is done, and the dry run of the
release workflow succeeded; the release itself is still open.

## One-time setup

1. Create the repository `https://github.com/harrtho/awtrixng` as a normal SHA-1
   repository, which is what the GitHub web page creates, and set it as the
   remote of this clone. Push `main` and `development`. A SHA-256 repository
   refuses pushes from this clone. The sign is `object-format=sha256` in the
   output of `git ls-remote origin` or of a command run with
   `GIT_TRACE_PACKET=1`.
2. The two actions of the release workflow are pinned, see "Pinned actions"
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

### Done by the owner

The owner reported on 2026-12-07: created as SHA-1, environment `pypi`, trusted
publisher, Dependabot, dry run succeeded. Tagging, pushing, approving the publish
and checking PyPI, see "Release", are still open.

## Pinned actions

The two actions of `.github/workflows/release.yml` are pinned to the commit of a
public tag, like the actions in `ci.yml`: the SHA, then the version as a comment.
This table is the record:

| Action | Version | Commit |
| --- | --- | --- |
| `actions/upload-artifact` | v4.6.2 | `ea165f8d65b6e75b540449e92b4886f43607fa02` |
| `actions/download-artifact` | v4.3.0 | `d3f86a106a0bac45b974a628896c90dbdf5c8093` |

To check a pin again, list the tag in the public repository of the action and
compare the commit. For an annotated tag, the line with the suffix `^{}` holds the
commit:

```sh
git ls-remote --tags https://github.com/actions/upload-artifact 'refs/tags/v4.6.2*'
git ls-remote --tags https://github.com/actions/download-artifact 'refs/tags/v4.3.0*'
```

A test fails for any `uses:` line that is not pinned to a SHA.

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
- Protect `main` with a ruleset, see below.

### Rulesets

A repository ruleset keeps `main` safe and its history linear. Create it under
Settings, Rules, Rulesets, New branch ruleset:

- Name: for example `main`. Enforcement status: Active.
- Target branches: Add target, Include default branch, which is `main`.
- Rules to tick: Restrict deletions, Block force pushes, Require linear history,
  Require a pull request before merging, and Require status checks to pass.
- Pull request: set the required approvals to 0 for a single maintainer, as
  nobody else can approve. The consequence is that the owner also needs a pull
  request for their own changes to `main`, unless the owner is added to the bypass
  list as a repository admin.
- Allowed merge methods of the pull request rule: Rebase only.
- Status checks: tick "Require branches to be up to date before merging" and add
  the jobs of `ci.yml` by their names: `Python 3.11`, `Python 3.12`,
  `Python 3.13`, `Python 3.14` (the `gate` job of the matrix) and `awtrix-linux`
  (the `integration` job). A check can only be added after it has run once.
- Bypass list: leave it empty to bind everyone, or add the repository admin role
  to let the owner push to `main` directly.

Tags are not covered by this ruleset. Create a second ruleset, New tag ruleset,
with the target `v*` and the rules Restrict deletions and Block force pushes, so
that a release tag cannot be moved or removed.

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
   apart from the read of the app list, which has not run on a clock yet, so a
   first failure may be a wrong expectation or a change since. Put what you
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
   branch. It builds and tests and never publishes. It succeeded on 2026-12-07,
   so run it again only if the workflow changed since.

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
compare links at its end. Between releases the version is a development version
`X.Y.Z.devN`, for example `0.2.0.dev0`. Set the final version before tagging,
because the release check requires the tag to match `project.version`.
