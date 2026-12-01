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
  files, and base classes for request and response models. An HSV color with a
  hue outside -2147483648 to 2147483647 raises `ValueError`, so it is not sent:
  for the first hue beyond either end, `awtrix-linux` showed another color than
  that of its angle.
- `device.state()` and `device.version()`.
- `device.capabilities()`, which is read once and then cached, and the checks
  that refuse a request for a feature that the clock does not have with
  `UnsupportedFeatureError`.
- `indicators.set()` and `indicators.clear()`. They raise `ValueError` without
  sending anything for an indicator number other than 1, 2 or 3. `set()` does so
  too for a call without a value, an invalid color and a blink or fade time
  outside 0 to 65535 ms, which the clock would store as 0.
- `display.state()`, `display.on()` and `display.off()`.
- `display.set_overlay()` for the weather overlay that all apps share and its
  speed, palette and blend, and the type `PaletteValue` for the palette. It
  raises `ValueError` without sending anything for:
  - a call without an argument, as there would be nothing to change;
  - a speed outside 0.1 to 10, which the clock would change to one of these two;
  - a speed or blend of `None`, which the clock would take as 0.1 and as off;
  - a speed or blend of another type, such as a `str`, which the clock would
    convert;
  - a palette color that is invalid, such as a channel above 255, which the clock
    would change to another color;
  - an overlay or palette of another type, as the library converts no types.
