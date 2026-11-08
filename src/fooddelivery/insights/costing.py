"""The cost model.

Three measurable quantities, no invented unit economics:

* **Revenue exposed** = affected orders x AOV. This is an upper bound on what is
  at stake if every affected order were lost, not a loss estimate.
* **Excess late minutes** = the summed overrun of the affected late orders.
* **Rating lift available** = the counterfactual mean rating if late orders had
  rated like on-time orders, minus the actual mean.

No refund rate, churn probability or customer lifetime value is applied. Those
would be assumptions about a simulated business, and a reader could not audit
them. The report states this limitation next to the numbers.
"""

from __future__ import annotations

import pandas as pd


def revenue_exposed(orders: int, aov: float) -> float:
    """Upper bound on revenue at stake, in INR (affected orders x AOV)."""
    return round(float(orders) * float(aov), 2)


def excess_late_minutes(frame: pd.DataFrame) -> float:
    """Summed minutes beyond the quoted ETA for a set of orders."""
    if frame.empty:
        return 0.0
    minutes = pd.to_numeric(frame["late_by_min"], errors="coerce").fillna(0.0)
    return round(float(minutes.sum()), 2)


def rating_counterfactual(delivered_frame: pd.DataFrame) -> dict[str, float]:
    """Mean rating if late orders had rated like on-time orders."""
    rated = delivered_frame.dropna(subset=["customer_rating", "is_late"])
    if rated.empty:
        return {}
    late_mask = rated["is_late"].astype(bool)
    late = rated[late_mask]
    on_time = rated[~late_mask]
    if late.empty or on_time.empty:
        return {}
    actual = float(rated["customer_rating"].mean())
    replaced = (
        rated["customer_rating"].sum()
        - late["customer_rating"].sum()
        + len(late) * float(on_time["customer_rating"].mean())
    )
    counterfactual = float(replaced / len(rated))
    return {
        "actual_mean": round(actual, 2),
        "counterfactual_mean": round(counterfactual, 2),
        "lift_stars": round(counterfactual - actual, 2),
    }
