# Releasing

This page is the checklist of the owner for a release. An agent never tags,
pushes or publishes. The one-time setup below is done, and the dry run of the
release workflow succeeded. The owner reported that version 0.1.0 was tagged and
published to PyPI, and that its GitHub release was made by hand. The steps under
"Release" are the template for the next release.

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
   `chore: Bump ...` for a dependency of uv. The pull requests aim at
   `development`, where the changes are collected until the next release.

### Done by the owner

The owner reported on 2026-12-07: created as SHA-1, environment `pypi`, trusted
publisher, Dependabot, dry run succeeded. Tagging, pushing, approving the publish
and checking PyPI, see "Release", are reported as done for version 0.1.0.

## Pinned actions

The two actions of `.github/workflows/release.yml` are pinned to the commit of a
public tag, like the actions in `ci.yml`: the SHA, then the version as a comment.
The job `github-release` reuses the pinned `actions/checkout` and
`actions/download-artifact`, so it adds no action. This table is the record:

| Action | Version | Commit |
| --- | --- | --- |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |

To check a pin again, list the tag in the public repository of the action and
compare the commit. For an annotated tag, the line with the suffix `^{}` holds the
commit:

```sh
git ls-remote --tags https://github.com/actions/upload-artifact 'refs/tags/v7.0.2*'
git ls-remote --tags https://github.com/actions/download-artifact 'refs/tags/v8.0.2*'
```

A test fails for any `uses:` line that is not pinned to a SHA.

## Keeping uv in step

Dependabot updates the `uses:` lines of the workflows and the dependencies of
`uv.lock`. Each dependency gets its own pull request and commit, titled
`ci: Bump ...` or `chore: Bump ...`, aimed at `development`. It does not change the
`version` input of the `setup-uv` steps in `ci.yml` and `release.yml`, nor the
bound of `uv_build` in `pyproject.toml`. Change all of them by hand, in one
commit. A test fails if they differ.

## Merging dependency updates

To keep the history of `main` and `development` linear, set this up once:

- In the repository settings under General, Pull Requests, untick merge commits
  and squash merging, and keep rebase merging.
- Protect `main` and `development` with rulesets, see below.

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
  `Python 3.13`, `Python 3.14` (the `gate` job of the matrix),
  `Windows, Python 3.14` (the `windows` job) and `awtrix-linux` (the
  `integration` job). A check can only be added after it has run once.
  `Windows, Python 3.14` is to be made required only once the job is green on
  `development`; it fails until the fixes for Windows are merged.
- Bypass list: leave it empty to bind everyone, or add the repository admin role
  to let the owner push to `main` directly.

The `development` branch gets a second branch ruleset with the same rules, so
that its history is linear too. Name it `development` and target it with Add
target, Include by pattern, `development`. Tick Restrict deletions and Require
linear history, and leave Block force pushes unticked: the owner rewrites
unpushed or unreleased commits of `development` with a rebase to fix them and
then force pushes with `git push --force-with-lease`. Do not tick Require a pull
request for `development`, so that the owner can push to it directly, as long as
the commits are linear. Pull requests of Dependabot are merged with Rebase.

Tags are not covered by these rulesets. Create a second ruleset, New tag ruleset,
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

   The script `scripts.check_upstream_routes` of the README (under Routes) is
   run with `docs/api/openapi.yaml` of the firmware repository, a file that is
   kept outside of this repository. Exit status 0 means that there is no
   difference in either list, neither a route that only the file has nor one
   that only the table has, and none is expected.

2. The integration tests against `awtrix-linux`: `tests/integration/run.sh`. It
   runs them on up to 4 containers at once; `AWTRIX_INTEGRATION_WORKERS=1` runs
   them in one container, one after the other. The round trip of a script is
   `tests/integration/test_scripts_round_trip.py`. The hardware tests read or
   change no script and nothing of the system, restart or reset no clock, restore
   no backup, upload no firmware, read no log, send no discovery and use no
   route of the layouts, the audio clip or the experimental features.
3. Set the variables of the clocks as the README describes under Hardware tests,
   and run the hardware tests on both clocks, first reading only, then with
   changes:

   ```sh
   uv run pytest tests/hardware --hardware
   uv run pytest tests/hardware --hardware --hardware-writes
   ```

   Do it with someone looking at the clocks, with `-s` to see the lines that start
   with `LOOK:`. The tests passed on the owner's TC001 and TC002 on 2026-12-07,
   apart from the read of the app list and the test that shows an app and moves
   to the next and the previous one, which passed on both clocks on 2026-12-09,
   so a first failure may be a wrong expectation or a change since. Put what you
   find in `docs/platforms.md` and fix the test or the library before you go on.

   The owner reported that all tests of `tests/hardware` passed on a TC001 and a
   TC002, run with `--hardware` and `--hardware-writes`. That run was made on 2026-12-13 with
   version 0.4.0, and it includes six tests that only read:

   - `test_the_audio_state_is_read` (TC001 and TC002)
   - `test_the_stations_are_read` (TC002 only, skipped on the TC001)
   - `test_the_melodies_are_read` (TC001 and TC002)
   - `test_the_mp3s_are_read` (TC001 and TC002)
   - `test_the_files_are_read` (TC001 and TC002)
   - `test_the_icon_origins_are_read` (TC001 and TC002)

   The output, the firmware versions and the skipped tests of that run were
   not seen, so nothing is known about what the clocks answered beyond that the tests
   passed. No write route of the audio, the melodies, the MP3 files, the files and
   the icons was ever seen on a clock: the hardware transport refuses all of them,
   and no hardware test plays, uploads, deletes, renames or saves anything.

   No hardware test reads or writes a script: the hardware transport refuses every
   script request (F53 to F64) with every option, and everything about the scripts
   was seen on `awtrix-linux` only.

   No hardware test reads or changes the configuration of the system or scans for
   Wi-Fi networks: the hardware transport refuses every request to `/api/v1/system`
   and below it (F65 to F67) with every option, whatever its method, body or query.
   What is known about the system was seen on `awtrix-linux` only, and the scan could
   only be seen there with an empty list.

   No hardware test reboots the clock, puts it to sleep or resets it to its
   factory state: the hardware transport refuses every request below
   `/api/v1/device/` (F05 to F07) with every option, whatever its method, body or
   query. What is known about the reboot, the sleep and the factory reset was seen
   on `awtrix-linux` only.

   No hardware test reads the log: the hardware transport refuses every request to a
   path that starts with `/api/v1/logs` (F08) with every option, whatever its
   method, body or query. What is known about the log was seen on `awtrix-linux`
   only.

   No hardware test reads the status of the script host or acts for it: the
   hardware transport refuses every request to a path that starts with
   `/api/v1/scripthost` (F70 and F71) with every option, whatever its method,
   body or query. What is known about the script host was seen on `awtrix-linux`
   only.

   No hardware test reads or changes the gamepads: the hardware transport
   refuses every request to a path that starts with `/api/v1/gamepad` (F72 to
   F76) with every option, whatever its method, body or query. What is known
   about the gamepads was seen on `awtrix-linux` only, and without Bluetooth.

   No hardware test reads or changes the MQTT trust: the hardware transport
   refuses every request to a path that starts with `/api/v1/mqtt` (F77 to F79)
   with every option, whatever its method, body or query. What is known about it
   was seen on `awtrix-linux` only.

   No hardware test reads or changes the voice assistant: the hardware transport
   refuses every request to a path that starts with `/api/v1/voice` (F80 to F82)
   with every option, whatever its method, body or query. The routes of the voice
   assistant were not seen on a clock.

   No hardware test reads or changes the speech voice: the hardware transport
   refuses every request to a path that starts with `/api/v1/speech` (F83 to F85)
   with every option, whatever its method, body or query. The routes of the
   speech voice were not seen on a clock.

   No hardware test reads or changes the activation answer: the hardware
   transport refuses every request to a path that starts with
   `/api/v1/activation` (F86 and F87) with every option, whatever its method,
   body or query. The routes of the activation were not seen on a clock.

   No hardware test reads or changes the script sign-ins: the hardware
   transport refuses every request to a path that starts with `/api/v1/oauth`
   (F88 to F93) with every option, whatever its method, body or query. What is
   known about them was seen on `awtrix-linux` only.

   No hardware test reads or changes the API keys: the hardware transport
   refuses every request to a path that starts with `/api/v1/secrets` (F94 to
   F97) with every option, whatever its method, body or query. What is known
   about them was seen on `awtrix-linux` only.

4. The example of section 3.3 of the specification, on the TC001 and on the
   TC002. It is one of the hardware tests, and it is sent without its sound. It
   was seen on the TC001 and the TC002 on 2026-12-07.
5. Check the date of the release in the heading `## [X.Y.Z] - YYYY-MM-DD` of
   `CHANGELOG.md`. The commit that sets the version carries a real date, as the
   release workflow fails on a tag unless that heading has a date of the form
   `YYYY-MM-DD` with digits. The date is that of the day on which the commit was
   made: if it differs from the date of the tag, change it before tagging. On a
   manual run a placeholder passes, so the dry run does not catch a wrong date:
   look at the heading yourself.
6. Run the release workflow by hand once (Actions, Release, Run workflow) on the
   branch. It builds and tests and never publishes. It succeeded on 2026-12-07,
   so run it again only if the workflow changed since.

### Hardware checks that are still open

Each needs the clock named in brackets, and a person who looks at it.

Version 0.7.0 is released without a run of these checks and without a run of the
hardware tests on a TC002: the manual hardware test does not gate it. This
deviates from the criterion of phase 7 of the specification that the features of
the TC002 are checked on a TC002, and the features are marked experimental for
that reason. Everything that the version adds was seen on `awtrix-linux` at
most.
The checks are the validation phase (phase 8 of the specification): every
feature is to be proven on a TC001 and a TC002, and version 1.0.0 is released
when those checks succeed.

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
  client refuses it for the TC001 without sending it (TC001). A body above 2 MiB
  is refused by the client for both clocks without being sent (both).
- The steps of `docs/manual-checks.md`: the system configuration, the Wi-Fi scan,
  the log, the UDP and the mDNS discovery and a reboot, which the hardware
  transport refuses or that no test sends. They are run by hand by the owner on
  both clocks, and no agent and no CI job runs them.
- Everything about the scripts: installing, reading and updating one, its
  settings and its data, the values that scripts share, its sounds and removing
  it (both). The hardware transport refuses every script request, so no hardware
  test does any of it, and nothing was played.
- The layouts (`Layout`) on a TC002, which the library lets through, and which
  were seen on `awtrix-linux` only (TC002).
- The audio clip (`audio.play_clip`), which makes a noise, with a person next to
  the clock. Step 42 of `docs/manual-checks.md` is run by hand, and `awtrix-linux`
  has no audio (TC002).
- The script host status (`script_host.status`), step 8 of
  `docs/manual-checks.md`, with a clock that is paired with a real script host
  (TC001), and the library refuses it for a TC002. Step 54 checks on the same
  clock that `oauth.list()` is refused without a request (TC001).
- The gamepads (`gamepad.state`, `gamepad.pair` and `gamepad.forget`), the steps 9
  to 11, with a Bluetooth controller (TC002).
- The MQTT trust (`mqtt_tls.state`), step 13 (TC002). `mqtt_tls.set_ca` and
  `mqtt_tls.delete_ca` are not part of any step.
- The virtual gamepad (`gamepad.start_remote`, `gamepad.stop_remote`,
  `gamepad.remote` and the senders of datagrams), the steps 44 to 48 of
  `docs/manual-checks.md`, with no phone (TC002). The hardware transport carries
  no UDP datagram, and `awtrix-linux` was the only target seen.
- The actions of the script host (`script_host.act`), step 56 (TC001, paired with
  a real script host), and step 57 (TC002, optional), which expects
  `UnsupportedFeatureError` before any request. It was seen on `awtrix-linux`
  only, and the key is never written down.
- The pushed app keeper (`PushedAppKeeper.reboot`), step 55 (TC002): a restart
  of the clock with pushed apps and a held notification, and whether they are
  back. It was seen on `awtrix-linux` only.
- The voice assistant (`voice.state`), step 43 (TC002). `voice.update` and
  `voice.start` are not part of any step, and none of the routes was seen.
- The speech voice (`speech.voice`, `speech.upload_voice` and
  `speech.delete_voice`), the steps 14 to 18, which make a noise (TC002).
- The activation (`activation.get` and `activation.set`), the steps 19 to 23
  (TC002). `activation.set(True)` is never run for a check.
- The sign-ins of scripts (`oauth.list`, `oauth.get`, `oauth.set_client`,
  `oauth.start`, `oauth.finish` and `oauth.sign_out`), with a real provider, the
  steps 24 to 32 of `docs/manual-checks.md` (TC002). The hardware transport
  refuses every request to `/api/v1/oauth`.
- The API keys of the scripts (`secrets.list`, `secrets.get`, `secrets.set` and
  `secrets.delete`), with a real service and a key that a person types in. The
  hardware transport refuses every request to `/api/v1/secrets`, so no hardware
  test does any of it. The steps 33 to 41 of `docs/manual-checks.md` are run by
  hand, and nothing was seen on a TC002.
- The backup of the library (`maintenance.create_backup` and
  `maintenance.restore_backup`), the steps 49 to 53 of `docs/manual-checks.md`
  (TC001 or TC002). The hardware transport stops both at the first request that it
  refuses.

The steps 8 to 57 of `docs/manual-checks.md` are run by hand by the owner, and no
agent and no CI job runs them.

Write the results into the sections of the TC001 and the TC002 in
`docs/platforms.md`.

## Release

1. Check that `project.version` in `pyproject.toml` is the version to release and
   that the working tree is clean.
2. Create a signed tag and push it. Only the owner does this:

   ```sh
   git tag -s vX.Y.Z
   git push origin vX.Y.Z
   ```

3. Open the run of the Release workflow. Approve the environment `pypi` when the
   publish job waits for it.
4. The job `github-release` runs after the publish job. It makes a GitHub release
   of the tag, see "The GitHub release" below, and needs no approval.
5. Look at the page of the project on PyPI: the readme renders, the links work,
   the classifiers and the license are right.
6. In a clean environment, install the release and import it:

   ```sh
   python -m venv /tmp/awtrixng-check
   /tmp/awtrixng-check/bin/pip install awtrixng==X.Y.Z
   /tmp/awtrixng-check/bin/python -I -c "import awtrixng; print(awtrixng.__version__)"
   ```

### The GitHub release

The job `github-release` of `.github/workflows/release.yml` needs the job
`publish`, so a GitHub release exists only after PyPI has accepted the files. It
runs for a pushed tag that starts with `v` only, never for a manual run. It
makes these steps:

- It reads the section `## [X.Y.Z] - date` of the tag's version from
  `CHANGELOG.md`, up to the next section, as the release notes. It fails if the
  section is empty.
- If no release of the tag exists, it creates one with the `gh` CLI that the
  runner has, with the title `awtrixng X.Y.Z` and the notes, and without files.
  A version with a PEP 440 pre-release segment (`a1`, `b2`, `rc1`, `.dev1`) makes
  a prerelease; `0.2.0.post1` and `0.2.0` do not. The option `--verify-tag`
  makes sure that the tag exists, so the job never creates a tag.
- In any case, it then uploads the files of the `dist` artifact with
  `--clobber`. A run that is repeated after a failed upload completes the files,
  and a green run means that they are there.
- If a release of the tag exists already, it logs that line, leaves the title and
  the notes as they are, and replaces the files of the same name. A release that
  was made by hand has its files replaced by the ones of the run. The release
  `v0.1.0` was made by hand, and the job does not run for it, as it runs on a new
  tag only.

The job needs no setup besides the permission: it sets `contents: write` at job
level, and nothing else, and the default permissions of the workflows of the
repository must not forbid that. Settings, Actions, General, Workflow
permissions may stay on read-only for the rest, as a permission set at job level
is allowed by it. A tag is not created by the job, so the tag ruleset is not
affected. The job has never run: it was checked by tests that read the file and
run its scripts with a fake `gh`, and not on GitHub.

## If a release is wrong

Do not delete it from PyPI. Yank it there, which keeps the version but stops
installers from choosing it, and fix the fault forward as the next patch version.

If the job `github-release` fails after PyPI accepted the files, the publish job
is not to be run again. Use "Re-run failed jobs" on the run, which runs the
failed job only, or create the release by hand with the same title, notes and
files. Never tag again.

A failed run publishes nothing. If the check or the build fails, fix the cause,
delete the tag on the remote and in the clone, and tag again; no file reached PyPI
yet. Do not re-tag once the publish job has run.

## After a release

Bump `project.version` to the next version, add an empty `## [Unreleased]` section
above the released one in `CHANGELOG.md` if it is not there, and update the
compare links at its end. Between releases the version is a development version
`X.Y.Z.devN`, for example `0.8.0.dev0`. Set the final version before tagging,
because the release check requires the tag to match `project.version`.
