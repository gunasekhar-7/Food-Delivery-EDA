"""Delivery performance: where the time goes and how often the ETA is missed."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fooddelivery.analysis.stats import wilson_interval

STAGES: tuple[tuple[str, str], ...] = (
    ("Preparation", "preparation_time_min"),
    ("Rider assignment", "rider_assignment_wait_min"),
    ("Pickup wait", "pickup_wait_min"),
    ("Last mile", "last_mile_time_min"),
)


def stage_summary(delivered_frame: pd.DataFrame) -> pd.DataFrame:
    """Mean, median and p90 of each delivery stage, plus its share of total time."""
    mean_total = float(pd.to_numeric(delivered_frame["total_time_min"], errors="coerce").mean())
    rows = []
    for label, column in STAGES:
        values = pd.to_numeric(delivered_frame[column], errors="coerce").dropna()
        rows.append(
            {
                "stage": label,
                "column": column,
                "orders": int(values.size),
                "mean_min": round(float(values.mean()), 2) if values.size else np.nan,
                "median_min": round(float(values.median()), 2) if values.size else np.nan,
                "p90_min": round(float(values.quantile(0.9)), 2) if values.size else np.nan,
                "share_of_total_pct": (
                    round(float(values.mean()) / mean_total * 100, 2)
                    if values.size and mean_total
                    else np.nan
                ),
            }
        )
    return pd.DataFrame(rows)


def lateness_summary(delivered_frame: pd.DataFrame) -> dict[str, float]:
    """Lateness rate with a Wilson interval, plus the size of the overrun."""
    verdict = delivered_frame["is_late"].dropna()
    late = int(verdict.astype(bool).sum())
    total = int(verdict.size)
    low, high = wilson_interval(late, total)
    late_minutes = pd.to_numeric(
        delivered_frame.loc[delivered_frame["is_late"].fillna(False), "late_by_min"],
        errors="coerce",
    ).dropna()
    return {
        "delivered_orders": total,
        "late_orders": late,
        "late_pct": round(late / total * 100, 2) if total else float("nan"),
        "late_pct_ci_low": round(low * 100, 2),
        "late_pct_ci_high": round(high * 100, 2),
        "median_late_min": round(float(late_minutes.median()), 2) if late else float("nan"),
        "p90_late_min": round(float(late_minutes.quantile(0.9)), 2) if late else float("nan"),
    }


def eta_bias(delivered_frame: pd.DataFrame) -> dict[str, float]:
    """Signed gap between actual and promised time; positive means slower."""
    total = pd.to_numeric(delivered_frame["total_time_min"], errors="coerce")
    promised = pd.to_numeric(delivered_frame["promised_eta_min"], errors="coerce")
    delta = (total - promised).dropna()
    if delta.empty:
        return {"orders": 0.0}
    return {
        "orders": float(delta.size),
        "mean_delta_min": round(float(delta.mean()), 2),
        "median_delta_min": round(float(delta.median()), 2),
        "p90_delta_min": round(float(delta.quantile(0.9)), 2),
        "within_5_min_pct": round(float((delta.abs() <= 5).mean() * 100), 2),
    }
