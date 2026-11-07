"""Reusable cleaning layer.

Every step is a pure function returning ``(frame, records)`` so that the same
logic can be composed by the pipeline, exercised by tests and audited through
the cleaning log without touching a notebook.

The pipeline is exported lazily. Importing it eagerly here would create a cycle:
``pipeline`` imports the reporting renderers, and ``reporting`` imports
``cleaning.records``, which triggers this module first.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - import-time only
    from fooddelivery.cleaning.pipeline import CleaningResult, run_cleaning

__all__ = ["CleaningResult", "run_cleaning"]


def __getattr__(name: str) -> Any:
    """Resolve the pipeline exports on first use (PEP 562)."""
    if name in __all__:
        from fooddelivery.cleaning import pipeline

        return getattr(pipeline, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
