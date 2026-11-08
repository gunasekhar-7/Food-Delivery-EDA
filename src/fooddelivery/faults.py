"""Explicit failure injection for operational drills.

Failures are opt-in: nothing is injected unless a checkpoint is requested. The
checkpoints sit at the pipeline's real boundaries, so a drill exercises the same
code path as an unexpected interruption instead of a parallel simulation.

Checkpoints
-----------
after_load        raw tables read; nothing written
after_clean       tables cleaned and validated; nothing written
before_write      the publish loop has not started
after_first_table orders CSV + Parquet written; the snapshot is now mixed
after_tables      every table and the quarantine are written; reports are not
"""

from __future__ import annotations

import os
from dataclasses import dataclass

ENV_VAR = "FOODDELIVERY_FAIL_AT"
CHECKPOINTS = (
    "after_load",
    "after_clean",
    "before_write",
    "after_first_table",
    "after_tables",
)


class InjectedFailure(RuntimeError):
    """Raised when a requested drill checkpoint is reached."""


@dataclass(frozen=True)
class FailureInjection:
    """A single, explicit checkpoint to fail at."""

    checkpoint: str | None = None

    @classmethod
    def from_environment(cls) -> FailureInjection:
        """Read the checkpoint from ``FOODDELIVERY_FAIL_AT``, if set."""
        return cls(os.environ.get(ENV_VAR) or None)

    def validate(self) -> None:
        """Reject an unknown checkpoint before the pipeline does any work."""
        if self.checkpoint is not None and self.checkpoint not in CHECKPOINTS:
            raise ValueError(
                f"Unknown failure checkpoint {self.checkpoint!r}; choose from "
                + ", ".join(CHECKPOINTS)
            )

    def check(self, name: str) -> None:
        """Fail when the pipeline reaches the requested checkpoint."""
        if self.checkpoint == name:
            raise InjectedFailure(
                f"Injected failure at checkpoint {name!r}. No data contract was violated; "
                "this is a drill. Recover with `python -m fooddelivery.cli backfill`."
            )
