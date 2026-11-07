"""Reusable cleaning layer.

Every step is a pure function returning ``(frame, records)`` so that the same
logic can be composed by the pipeline, exercised by tests and audited through
the cleaning log without touching a notebook.
"""

from __future__ import annotations

from fooddelivery.cleaning.pipeline import CleaningResult, run_cleaning

__all__ = ["CleaningResult", "run_cleaning"]
