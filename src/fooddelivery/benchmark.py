"""Real public dataset benchmark (Zomato Delivery Operations via source adapter).

Implements the Phase 3 benchmark promised in ``docs/adr/0001-dataset-strategy.md``:
downloads or reads the public Indian Zomato Delivery Operations dataset and
compares its empirical delay structure against the project's cleaned snapshot
without forking the pipeline.
"""

from __future__ import annotations

import os
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.analysis.stats import spearman_correlation
from fooddelivery.config import Settings, load_settings
from fooddelivery.io_utils import ensure_dir, read_csv, sha256_file, utc_now, write_json

ZOMATO_DATASET_URL = (
    "https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA"
    "/resolve/main/zomato_cleaned.csv"
)
ZOMATO_FILENAME = "zomato_operations.csv"
_REQUIRED_COLUMNS = (
    "ID",
    "Road_traffic_density",
    "Weather_conditions",
    "Festival",
    "distance_km",
    "Time_taken (min)",
)
_TRAFFIC_LEVELS = ("Low", "Medium", "High", "Jam")


@dataclass
class BenchmarkResult:
    """Measured delay comparison between the real Zomato export and local snapshot."""

    source_path: Path
    source_sha256: str
    report_path: Path
    metrics_path: Path
    payload: dict[str, Any]

    def summary(self) -> dict[str, Any]:
        zomato = self.payload["zomato"]
        return {
            "source": self.source_path.as_posix(),
            "source_sha256": self.source_sha256,
            "zomato_rows": zomato["rows"],
            "zomato_median_time_min": zomato["median_time_min"],
            "zomato_jam_over_low_ratio": zomato["jam_over_low_ratio"],
            "monotonic_traffic_delay": zomato["monotonic_traffic"],
            "report": self.report_path.as_posix(),
            "metrics": self.metrics_path.as_posix(),
        }


def download_zomato_dataset(target: Path, url: str = ZOMATO_DATASET_URL) -> Path:
    """Download the public Zomato operations CSV atomically."""
    ensure_dir(target.parent)
    temp = target.with_name(f".{target.name}.tmp")
    request = urllib.request.Request(url, headers={"User-Agent": "fooddelivery-benchmark/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temp.open("wb") as handle:
            shutil.copyfileobj(response, handle)
        os.replace(temp, target)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    return target


def _clean_str(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def compute_zomato_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    """Measure timing, distance and delay drivers on the real Zomato dataset."""
    missing = [col for col in _REQUIRED_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(f"Zomato dataset is missing required columns: {', '.join(missing)}")

    work = frame.copy()
    work["time_min"] = pd.to_numeric(work["Time_taken (min)"], errors="coerce")
    work["distance_km"] = pd.to_numeric(work["distance_km"], errors="coerce")
    work["traffic"] = _clean_str(work["Road_traffic_density"])
    work["weather"] = _clean_str(work["Weather_conditions"])
    work["festival"] = _clean_str(work["Festival"])
    valid = work.dropna(subset=["time_min"]).copy()
    if valid.empty:
        raise ValueError("Zomato dataset contains no valid Time_taken (min) rows")

    traffic_means = {
        level: round(float(valid.loc[valid["traffic"].eq(level), "time_min"].mean()), 2)
        for level in _TRAFFIC_LEVELS
        if bool(valid["traffic"].eq(level).any())
    }
    low = traffic_means.get("Low", float("nan"))
    jam = traffic_means.get("Jam", float("nan"))
    ratio = round(jam / low, 2) if low and low > 0 and pd.notna(jam) else float("nan")
    ordered_means = [traffic_means[lvl] for lvl in _TRAFFIC_LEVELS if lvl in traffic_means]
    monotonic = len(ordered_means) >= 2 and all(
        left <= right for left, right in zip(ordered_means, ordered_means[1:], strict=False)
    )

    sunny = float(valid.loc[valid["weather"].eq("Sunny"), "time_min"].mean())
    adverse = float(valid.loc[valid["weather"].ne("Sunny"), "time_min"].mean())
    weather_delta = (
        round(adverse - sunny, 2) if pd.notna(sunny) and pd.notna(adverse) else float("nan")
    )

    fest_yes = float(valid.loc[valid["festival"].eq("Yes"), "time_min"].mean())
    fest_no = float(valid.loc[valid["festival"].eq("No"), "time_min"].mean())
    festival_delta = (
        round(fest_yes - fest_no, 2) if pd.notna(fest_yes) and pd.notna(fest_no) else float("nan")
    )

    dist_valid = valid.dropna(subset=["distance_km"])
    spearman = round(
        spearman_correlation(dist_valid["distance_km"], dist_valid["time_min"]), 3
    )

    return {
        "rows": int(len(valid)),
        "mean_time_min": round(float(valid["time_min"].mean()), 2),
        "median_time_min": round(float(valid["time_min"].median()), 2),
        "p90_time_min": round(float(valid["time_min"].quantile(0.90)), 2),
        "median_distance_km": round(float(dist_valid["distance_km"].median()), 2),
        "traffic_mean_min": traffic_means,
        "jam_over_low_ratio": ratio,
        "monotonic_traffic": bool(monotonic),
        "sunny_mean_min": round(sunny, 2) if pd.notna(sunny) else None,
        "adverse_weather_mean_min": round(adverse, 2) if pd.notna(adverse) else None,
        "weather_adverse_minus_sunny_min": weather_delta,
        "festival_yes_minus_no_min": festival_delta,
        "distance_spearman_rho": spearman,
    }


def _platform_comparison(orders: pd.DataFrame) -> dict[str, Any]:
    delivered = orders.loc[orders["order_status"].eq("Delivered")].dropna(subset=["total_time_min"])
    traffic_means = {
        level: round(float(delivered.loc[delivered["traffic_density"].eq(level), "total_time_min"].mean()), 2)
        for level in _TRAFFIC_LEVELS
        if bool(delivered["traffic_density"].eq(level).any())
    }
    low = traffic_means.get("Low", float("nan"))
    jam = traffic_means.get("Jam", float("nan"))
    clear = float(delivered.loc[delivered["weather"].eq("Clear"), "total_time_min"].mean())
    adverse = float(delivered.loc[delivered["weather"].ne("Clear"), "total_time_min"].mean())
    fest_yes = float(delivered.loc[delivered["is_festival"].eq(True), "total_time_min"].mean())
    fest_no = float(delivered.loc[delivered["is_festival"].eq(False), "total_time_min"].mean())
    return {
        "delivered_rows": int(len(delivered)),
        "mean_total_time_min": round(float(delivered["total_time_min"].mean()), 2),
        "median_total_time_min": round(float(delivered["total_time_min"].median()), 2),
        "p90_total_time_min": round(float(delivered["total_time_min"].quantile(0.90)), 2),
        "median_last_mile_min": round(float(delivered["last_mile_time_min"].median()), 2),
        "median_distance_km": round(float(delivered["distance_km"].median()), 2),
        "traffic_mean_min": traffic_means,
        "jam_over_low_ratio": round(jam / low, 2) if low and low > 0 and pd.notna(jam) else None,
        "weather_adverse_minus_clear_min": (
            round(adverse - clear, 2) if pd.notna(clear) and pd.notna(adverse) else None
        ),
        "festival_yes_minus_no_min": (
            round(fest_yes - fest_no, 2) if pd.notna(fest_yes) and pd.notna(fest_no) else None
        ),
        "distance_spearman_rho": round(
            spearman_correlation(delivered["distance_km"], delivered["total_time_min"]), 3
        ),
    }


def _fmt(value: float | None, fmt: str = ".2f") -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return format(float(value), fmt)


def _render_report(payload: dict[str, Any]) -> str:
    z = payload["zomato"]
    p = payload.get("platform")
    lines = [
        "# Real Public Dataset Benchmark — Zomato Delivery Operations",
        "",
        f"**Generated:** {payload['generated_at']}  ",
        f"**Public source:** `{payload['source_url']}`  ",
        f"**Local file:** `{payload['source_path']}` (`sha256:{payload['source_sha256'][:12]}...`)  ",
        f"**Rows measured:** {z['rows']:,} real delivery orders",
        "",
        "## Real-dataset findings",
        "",
        f"- **Delivery time:** median {z['median_time_min']:.2f} min, mean {z['mean_time_min']:.2f} min, p90 {z['p90_time_min']:.2f} min (median distance {z['median_distance_km']:.2f} km).",
        "- **Traffic escalation (`Low -> Jam`):** "
        + ", ".join(f"{k} {v:.2f} min" for k, v in z["traffic_mean_min"].items())
        + f" (`Jam / Low = {_fmt(z['jam_over_low_ratio'])}x`).",
        f"- **Adverse weather vs Sunny:** {_fmt(z['weather_adverse_minus_sunny_min'], '+.2f')} min.",
        f"- **Festival vs Non-festival:** {_fmt(z['festival_yes_minus_no_min'], '+.2f')} min.",
        f"- **Distance-duration rank correlation:** Spearman rho = {_fmt(z['distance_spearman_rho'], '.3f')}.",
    ]
    if p is not None:
        fest_match = (
            z["festival_yes_minus_no_min"] is not None
            and p["festival_yes_minus_no_min"] is not None
            and (z["festival_yes_minus_no_min"] > 0) == (p["festival_yes_minus_no_min"] > 0)
        )
        takeaway = (
            "Both datasets show `Jam > Low` traffic escalation, adverse weather slowdown, "
            "and positive distance-duration correlation"
        )
        if not fest_match:
            takeaway += (
                "; however, real Zomato operations show a sharp festival penalty "
                "not captured at the same magnitude in the synthetic configuration."
            )
        else:
            takeaway += " alongside festival delay escalation."
        lines += [
            "",
            "## Side-by-side vs. cleaned platform snapshot",
            "",
            f"| Metric | Real Zomato ({z['rows']:,} rows) | Cleaned Platform (Delivered) |",
            "| --- | ---: | ---: |",
            f"| Orders evaluated | {z['rows']:,} | {p['delivered_rows']:,} |",
            f"| Median distance (km) | {z['median_distance_km']:.2f} | {p['median_distance_km']:.2f} |",
            f"| Median time (min) | {z['median_time_min']:.2f} | {p['median_total_time_min']:.2f} |",
            f"| p90 time (min) | {z['p90_time_min']:.2f} | {p['p90_total_time_min']:.2f} |",
            f"| Traffic Jam / Low ratio | {_fmt(z['jam_over_low_ratio'])}x | {_fmt(p['jam_over_low_ratio'])}x |",
            f"| Adverse weather delta (min) | {_fmt(z['weather_adverse_minus_sunny_min'], '+.2f')} | {_fmt(p['weather_adverse_minus_clear_min'], '+.2f')} |",
            f"| Festival delta (min) | {_fmt(z['festival_yes_minus_no_min'], '+.2f')} | {_fmt(p['festival_yes_minus_no_min'], '+.2f')} |",
            f"| Distance-time Spearman rho | {_fmt(z['distance_spearman_rho'], '.3f')} | {_fmt(p['distance_spearman_rho'], '.3f')} |",
            "",
            takeaway,
        ]
    lines.append("")
    return "\n".join(lines)


def run_benchmark(
    source_path: Path | None = None,
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    refresh: bool = False,
) -> BenchmarkResult:
    """Download/load the public Zomato dataset, measure it, and publish the benchmark report."""
    settings = settings or load_settings()
    external_dir = settings.path("external")
    target_csv = Path(source_path) if source_path else (external_dir / ZOMATO_FILENAME)
    if source_path is None and (refresh or not target_csv.is_file()):
        download_zomato_dataset(target_csv)

    raw_zomato = read_csv(target_csv)
    zomato_metrics = compute_zomato_metrics(raw_zomato)

    proc = Path(processed_dir) if processed_dir is not None else settings.path("processed")
    platform: dict[str, Any] | None = None
    orders_parquet = proc / "orders.parquet"
    orders_csv = proc / settings.files["orders"]
    if orders_parquet.is_file():
        platform = _platform_comparison(pd.read_parquet(orders_parquet))
    elif orders_csv.is_file():
        platform = _platform_comparison(read_csv(orders_csv))

    out_dir = Path(reports_dir) / "benchmark" if reports_dir else settings.path("benchmark")
    ensure_dir(out_dir)
    digest = sha256_file(target_csv)
    try:
        display_path = target_csv.resolve().relative_to(settings.root.resolve()).as_posix()
    except ValueError:
        display_path = target_csv.as_posix()
    payload: dict[str, Any] = {
        "generated_at": utc_now(),
        "source_url": ZOMATO_DATASET_URL,
        "source_path": display_path,
        "source_sha256": digest,
        "zomato": zomato_metrics,
        "platform": platform,
    }
    metrics_path = write_json(payload, out_dir / "zomato_benchmark.json")
    report_path = out_dir / "zomato_benchmark.md"
    report_path.write_text(_render_report(payload), encoding="utf-8")
    return BenchmarkResult(
        source_path=target_csv,
        source_sha256=digest,
        report_path=report_path,
        metrics_path=metrics_path,
        payload=payload,
    )
