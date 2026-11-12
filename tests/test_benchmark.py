"""Offline tests for the public Zomato operations benchmark adapter."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from fooddelivery import cli
from fooddelivery.benchmark import compute_zomato_metrics, run_benchmark
from fooddelivery.config import Settings, load_settings


def _sample_zomato_csv(path: Path) -> Path:
    frame = pd.DataFrame(
        {
            "ID": ["1", "2", "3", "4", "5", "6"],
            "Road_traffic_density": ["Low", "Medium", "High", "Jam", "Jam", "Low"],
            "Weather_conditions": ["Sunny", "Cloudy", "Fog", "Stormy", "Sunny", "Sunny"],
            "Festival": ["No", "No", "No", "Yes", "Yes", "No"],
            "distance_km": [2.0, 5.0, 8.0, 12.0, 10.0, 3.0],
            "Time_taken (min)": [15.0, 22.0, 30.0, 44.0, 38.0, 17.0],
        }
    )
    frame.to_csv(path, index=False)
    return path


def test_compute_zomato_metrics_measures_delay_structure(tmp_path: Path) -> None:
    csv_path = _sample_zomato_csv(tmp_path / "zomato.csv")
    metrics = compute_zomato_metrics(pd.read_csv(csv_path))
    assert metrics["rows"] == 6
    assert metrics["monotonic_traffic"] is True
    assert metrics["jam_over_low_ratio"] > 2.0
    assert metrics["weather_adverse_minus_sunny_min"] > 0.0
    assert metrics["festival_yes_minus_no_min"] > 0.0
    assert metrics["distance_spearman_rho"] > 0.9


def test_compute_zomato_metrics_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing required columns"):
        compute_zomato_metrics(pd.DataFrame({"ID": ["1"]}))


def test_cli_benchmark_runs_against_local_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = load_settings()
    paths = {name: tmp_path / name for name in base.paths}
    settings: Settings = replace(base, paths=paths)
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(cli, "load_settings", lambda: settings)

    csv_path = _sample_zomato_csv(tmp_path / "zomato.csv")
    assert cli.main(["benchmark", "--input", str(csv_path)]) == 0
    payload = json.loads((paths["benchmark"] / "zomato_benchmark.json").read_text(encoding="utf-8"))
    assert payload["zomato"]["rows"] == 6
    assert (paths["benchmark"] / "zomato_benchmark.md").is_file()


def test_run_benchmark_compares_against_processed_snapshot(
    tmp_path: Path,
) -> None:
    csv_path = _sample_zomato_csv(tmp_path / "zomato.csv")
    processed = tmp_path / "processed"
    processed.mkdir()
    pd.DataFrame(
        {
            "order_status": ["Delivered", "Delivered"],
            "traffic_density": ["Low", "Jam"],
            "weather": ["Clear", "Heavy Rain"],
            "is_festival": [False, True],
            "distance_km": [2.0, 9.0],
            "last_mile_time_min": [8.0, 22.0],
            "total_time_min": [20.0, 42.0],
        }
    ).to_parquet(processed / "orders.parquet", index=False)

    result = run_benchmark(
        source_path=csv_path,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
    )
    assert result.payload["platform"]["delivered_rows"] == 2
    assert "Side-by-side vs. cleaned platform snapshot" in result.report_path.read_text(
        encoding="utf-8"
    )

