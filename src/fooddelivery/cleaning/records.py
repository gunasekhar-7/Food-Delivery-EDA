"""Audit records for every cleaning step.

A cleaning step is only trusted if it can say what it changed, how much it
changed and why. Every function in this package returns one or more
``CleaningRecord`` objects alongside the transformed frame, and the pipeline
writes them to the cleaning log without re-deriving any numbers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class CleaningRecord:
    """One auditable transformation."""

    step_id: str
    issue: str
    table: str
    columns: str
    rows_affected: int
    rows_modified: int
    rows_removed: int
    strategy: str
    justification: str
    before_metric: str = ""
    after_metric: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def records_to_frame(records: list[CleaningRecord]) -> pd.DataFrame:
    """Build the cleaning-log frame, preserving step order."""
    if not records:
        return pd.DataFrame(
            columns=[
                "step_id",
                "issue",
                "table",
                "columns",
                "rows_affected",
                "rows_modified",
                "rows_removed",
                "strategy",
                "justification",
                "before_metric",
                "after_metric",
            ]
        )
    return pd.DataFrame([record.to_dict() for record in records])


def write_cleaning_log(records: list[CleaningRecord], path: Path) -> Path:
    """Write the cleaning log as UTF-8 CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    records_to_frame(records).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return path


def summarise(records: list[CleaningRecord]) -> dict[str, int]:
    """Aggregate the log into the three numbers that matter."""
    return {
        "steps": len(records),
        "rows_modified": sum(record.rows_modified for record in records),
        "rows_removed": sum(record.rows_removed for record in records),
    }
