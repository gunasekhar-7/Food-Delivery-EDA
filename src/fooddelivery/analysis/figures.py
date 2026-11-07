"""Deterministic, headless figures.

The Agg canvas is used directly instead of ``pyplot`` so the figures render the
same way on a developer machine, in CI and inside a notebook. Every function
returns the path it wrote (or ``None`` when there is nothing to plot), which
lets the report link exactly the figures that were produced.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

PRIMARY = "#2F6F9F"
ACCENT = "#C8553D"
MUTED = "#8A9BA8"
GRID = "#DCE2E7"

matplotlib.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "axes.edgecolor": "#6B7785",
        "xtick.color": "#3C4652",
        "ytick.color": "#3C4652",
        "axes.labelcolor": "#3C4652",
    }
)


def _figure(width: float = 9.0, height: float = 4.6) -> Figure:
    figure = Figure(figsize=(width, height), facecolor="white")
    FigureCanvasAgg(figure)
    return figure


def _axes(figure: Figure) -> Axes:
    axes = figure.add_subplot(111)
    axes.grid(axis="y", color=GRID, linewidth=0.7)
    axes.set_axisbelow(True)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    return axes


def _save(figure: Figure, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(path, dpi=144, bbox_inches="tight", facecolor="white")
    return path


def plot_demand_by_hour(demand: pd.DataFrame, path: Path) -> Path | None:
    """Orders by hour of day."""
    if demand.empty:
        return None
    figure = _figure()
    axes = _axes(figure)
    axes.bar(demand["order_hour"].astype(int), demand["orders"], color=PRIMARY, width=0.72)
    axes.set_xlabel("Hour of day (IST)")
    axes.set_ylabel("Orders")
    axes.set_title("Orders by hour of day")
    axes.set_xticks(range(0, 24, 2))
    return _save(figure, path)


def plot_demand_by_weekday(demand: pd.DataFrame, path: Path) -> Path | None:
    """Orders by weekday."""
    if demand.empty:
        return None
    figure = _figure()
    axes = _axes(figure)
    axes.bar(demand["order_day_of_week"].astype(str), demand["orders"], color=PRIMARY, width=0.7)
    axes.set_ylabel("Orders")
    axes.set_title("Orders by weekday")
    axes.tick_params(axis="x", rotation=20)
    return _save(figure, path)


def plot_monthly_trend(monthly: pd.DataFrame, path: Path) -> Path | None:
    """Placed and delivered orders per month."""
    if monthly.empty:
        return None
    figure = _figure(height=4.4)
    axes = _axes(figure)
    dates = pd.to_datetime(monthly["month_start"])
    axes.plot(dates, monthly["orders"], color=PRIMARY, marker="o", linewidth=1.8, label="Placed")
    axes.plot(
        dates, monthly["delivered"], color=MUTED, marker="o", linewidth=1.4, label="Delivered"
    )
    axes.set_ylabel("Orders")
    axes.set_title("Monthly order volume")
    axes.legend(frameon=False, loc="lower right")
    figure.autofmt_xdate(rotation=45)
    return _save(figure, path)


def plot_stage_breakdown(stages: pd.DataFrame, path: Path) -> Path | None:
    """Median minutes spent in each delivery stage."""
    if stages.empty:
        return None
    data = stages.dropna(subset=["median_min"]).sort_values("median_min")
    if data.empty:
        return None
    figure = _figure(height=3.8)
    axes = _axes(figure)
    axes.barh(data["stage"], data["median_min"], color=PRIMARY, height=0.62)
    for row, value in zip(data["stage"], data["median_min"], strict=True):
        axes.text(float(value) + 0.3, row, f"{float(value):.1f} min", va="center", fontsize=8)
    axes.set_xlabel("Median minutes")
    axes.set_title("Where delivery time goes")
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", color=GRID, linewidth=0.7)
    return _save(figure, path)


def plot_lateness_distribution(delivered_frame: pd.DataFrame, path: Path) -> Path | None:
    """Distribution of minutes overdue for late orders."""
    late_minutes = pd.to_numeric(delivered_frame["late_by_min"], errors="coerce").dropna()
    late_minutes = late_minutes[late_minutes > 0]
    if late_minutes.empty:
        return None
    figure = _figure()
    axes = _axes(figure)
    axes.hist(np.clip(late_minutes, 0, 60), bins=range(0, 65, 5), color=ACCENT, edgecolor="white")
    axes.set_xlabel("Minutes late (capped at 60)")
    axes.set_ylabel("Late orders")
    axes.set_title("How late late orders are")
    return _save(figure, path)


def plot_lateness_by_hour(demand: pd.DataFrame, path: Path) -> Path | None:
    """Lateness rate by hour of day."""
    data = demand.dropna(subset=["late_pct"])
    if data.empty:
        return None
    figure = _figure()
    axes = _axes(figure)
    axes.plot(
        data["order_hour"].astype(int), data["late_pct"], color=ACCENT, marker="o", linewidth=1.8
    )
    axes.set_xlabel("Hour of day (IST)")
    axes.set_ylabel("Late orders (%)")
    axes.set_title("Late rate by hour of day")
    axes.set_xticks(range(0, 24, 2))
    axes.set_ylim(bottom=0)
    return _save(figure, path)


def plot_restaurant_lateness(scorecard: pd.DataFrame, path: Path) -> Path | None:
    """The ten restaurants with the highest late rate."""
    if scorecard.empty:
        return None
    data = scorecard.head(10).sort_values("late_pct")
    figure = _figure(height=4.4)
    axes = _axes(figure)
    axes.barh(data["restaurant_name"], data["late_pct"], color=ACCENT, height=0.62)
    axes.set_xlabel("Late orders (%)")
    axes.set_title("Highest late rate among restaurants with enough volume")
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", color=GRID, linewidth=0.7)
    return _save(figure, path)


def plot_zone_lateness(scorecard: pd.DataFrame, path: Path) -> Path | None:
    """Late rate by delivery zone."""
    if scorecard.empty:
        return None
    data = scorecard.sort_values("late_pct")
    figure = _figure(height=4.6)
    axes = _axes(figure)
    axes.barh(data["zone_name"], data["late_pct"], color=PRIMARY, height=0.62)
    axes.set_xlabel("Late orders (%)")
    axes.set_title("Late rate by delivery zone")
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", color=GRID, linewidth=0.7)
    return _save(figure, path)


def plot_satisfaction_bands(bands: pd.DataFrame, path: Path) -> Path | None:
    """Mean rating by lateness band."""
    if bands.empty:
        return None
    figure = _figure()
    axes = _axes(figure)
    axes.bar(bands["band"].astype(str), bands["mean_rating"], color=PRIMARY, width=0.62)
    axes.set_ylabel("Mean rating (1-5)")
    axes.set_title("Mean rating by lateness band")
    axes.set_ylim(1.0, 5.0)
    axes.tick_params(axis="x", rotation=12)
    return _save(figure, path)


def plot_outcomes(outcomes: pd.DataFrame, path: Path) -> Path | None:
    """Share of each final order status."""
    if outcomes.empty:
        return None
    data = outcomes.sort_values("share_pct")
    figure = _figure(height=3.8)
    axes = _axes(figure)
    axes.barh(data["order_status"], data["share_pct"], color=MUTED, height=0.62)
    axes.set_xlabel("Share of orders (%)")
    axes.set_title("Order outcomes")
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", color=GRID, linewidth=0.7)
    return _save(figure, path)
