"""The result of restoring a backup."""

from collections.abc import Iterator
from typing import Any

from pydantic import Field, StrictBool, StrictInt, StrictStr

from awtrixng.models.base import ResponseModel

_Count = StrictInt | None


class RestoreApplied(ResponseModel):
    """How many entries of a backup the clock applied, by kind.

    Every count is the number of entries or, for a single file such as the
    settings, 0 or 1. A count is ``None`` when the clock did not send it, so
    that a clock with fewer kinds of data, or a newer one, does not fail the
    answer. ``skipped`` counts the entries that were not applied, such as an
    unknown entry or one that was not valid. A count that is not a whole number
    of at least 0 is not valid, and nothing is converted.

    By the upstream description ``wifi`` and ``system`` are saved and take effect
    after a restart of the clock, while the settings and the radio stations take
    effect at once. Unknown keys are kept in ``model_extra``.
    """

    wifi: _Count = Field(default=None, ge=0)
    system: _Count = Field(default=None, ge=0)
    settings: _Count = Field(default=None, ge=0)
    app_loop: _Count = Field(default=None, ge=0)
    radio_stations: _Count = Field(default=None, ge=0)
    icons: _Count = Field(default=None, ge=0)
    icon_origins: _Count = Field(default=None, ge=0)
    melodies: _Count = Field(default=None, ge=0)
    palettes: _Count = Field(default=None, ge=0)
    mp3: _Count = Field(default=None, ge=0)
    scripts: _Count = Field(default=None, ge=0)
    skipped: _Count = Field(default=None, ge=0)


class RestoreResult(ResponseModel):
    """What the clock answered to a restore, as ``maintenance.restore`` reads it.

    ``ok`` is ``True`` if the backup was read to its end and ``False`` if the
    clock rejected it, which is then raised as ``RestoreRejectedError`` with this
    result in its ``result`` attribute. ``error`` is the reason of a rejection and
    ``None`` otherwise. ``applied`` counts what was applied, and a rejection can
    follow entries that were applied already, which stay applied. ``warnings`` are
    the notes of the clock about entries that it skipped.

    A warning or an error can name the entries of the file, and an entry has the
    name that the person who made the backup gave it. ``error``, ``warnings`` and
    the unknown keys are left out of ``repr`` and ``str``, which show ``ok``, the
    counts and the number of warnings, and the messages of errors show no value.
    ``model_dump``, ``model_dump_json``, ``==``, ``model_extra`` and the
    attributes do use them.

    Nothing here was seen on a hardware clock.
    """

    ok: StrictBool
    error: StrictStr | None = Field(default=None, repr=False)
    applied: RestoreApplied = Field(default_factory=RestoreApplied)
    warnings: list[StrictStr] = Field(default_factory=list, repr=False)

    def __repr_args__(self) -> Iterator[tuple[str | None, Any]]:
        # The unknown keys are in model_extra, which the default repr shows.
        yield "ok", self.ok
        yield "applied", self.applied
        yield "warning_count", len(self.warnings)
