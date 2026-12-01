# Changelog

All notable changes to this package are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the package uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `AwtrixClient` and `AsyncAwtrixClient` with a configurable port and
  timeouts, HTTP Basic authentication and retries while the clock is busy.
- Exceptions for network problems, error answers and invalid answers, all
  derived from `AwtrixError`.
- Types for colors, durations, secrets and the names of apps, melodies and MP3
  files, and base classes for request and response models.
- `device.state()` and `device.version()`.
- `device.capabilities()`, which is read once and then cached, and the checks
  that refuse a request for a feature that the clock does not have with
  `UnsupportedFeatureError`.
- `indicators.set()` and `indicators.clear()`. They raise `ValueError` without
  sending anything for an indicator number other than 1, 2 or 3. `set()` does so
  too for a call without a value, an invalid color and a blink or fade time
  outside 0 to 65535 ms, which the clock would store as 0.
