r"""Dataset build orchestration.

Wires the pieces together in a fixed order:

    dimensions -> order lifecycle -> defect injection -> raw CSVs
                                                \-> ground truth + audit manifest

The ground truth is written to ``data/reference/`` and is never modified by the
pipeline. Phase 2 tests use it to measure how much of each defect the cleaning
layer recovered.
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from fooddelivery import __version__
from fooddelivery.config import load_generation_config, load_settings
from fooddelivery.generation.dimensions import build_dimensions
from fooddelivery.generation.issues import DefectRecord, inject_defects
from fooddelivery.generation.model import build_orders
from fooddelivery.io_utils import ensure_dir, format_datetime, utc_now, write_csv, write_json

DATETIME_COLUMNS = {
    "orders": [
        "order_placed_at",
        "order_accepted_at",
        "prep_completed_at",
        "picked_up_at",
        "delivered_at",
        "cancelled_at",
    ],
    "restaurants": ["onboarded_on"],
    "riders": ["joined_on"],
    "customers": ["signup_date"],
    "calendar": ["calendar_date"],
    "zones": [],
}

DATE_COLUMNS = {
    "restaurants": ["onboarded_on"],
    "riders": ["joined_on"],
    "customers": ["signup_date"],
    "calendar": ["calendar_date"],
}

TABLE_ORDER = ["orders", "restaurants", "riders", "customers", "zones", "calendar"]


@dataclass
class BuildResult:
    """Summary of a dataset generation run."""

    seed: int
    raw_dir: Path
    reference_dir: Path
    tables: dict[str, pd.DataFrame]
    truth: dict[str, pd.DataFrame]
    defects: list[DefectRecord]
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    manifest_path: Path | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "raw_dir": self.raw_dir.as_posix(),
            "tables": {name: int(len(frame)) for name, frame in self.tables.items()},
            "defects": {record.defect_id: record.rows_affected for record in self.defects},
            "files": {name: record["sha256"][:12] for name, record in self.files.items()},
        }


def _serialise(frame: pd.DataFrame, table: str) -> pd.DataFrame:
    """Render dates as fixed-width strings so CSV output is deterministic."""
    out = frame.copy()
    for column in DATETIME_COLUMNS.get(table, []):
        if column in out.columns and pd.api.types.is_datetime64_any_dtype(out[column]):
            out[column] = format_datetime(out[column])
        elif column in out.columns:
            # Already mixed (defect layer) - leave the source strings untouched.
            del column
    for column in DATE_COLUMNS.get(table, []):
        if column in out.columns and pd.api.types.is_datetime64_any_dtype(out[column]):
            out[column] = out[column].dt.strftime("%Y-%m-%d")
    return out


def build_dataset(
    seed: int | None = None,
    target_orders: int | None = None,
    raw_dir: Path | None = None,
    reference_dir: Path | None = None,
    sample_dir: Path | None = None,
    write_sample: bool = True,
    cfg: dict[str, Any] | None = None,
    logger: Any | None = None,
) -> BuildResult:
    """Generate the full synthetic dataset and its audit artefacts."""
    settings = load_settings()
    config = cfg if cfg is not None else load_generation_config()
    config = dict(config)

    if target_orders is not None:
        config["target_orders"] = int(target_orders)
    run_seed = int(seed if seed is not None else config["seed"])

    raw_path = ensure_dir(raw_dir or settings.path("raw"))
    reference_path = ensure_dir(reference_dir or settings.path("reference"))

    if logger:
        logger.info("Generating dataset with seed=%s, orders=%s", run_seed, config["target_orders"])

    seed_sequence = np.random.SeedSequence(run_seed)
    children = seed_sequence.spawn(5)
    rngs = {
        "restaurants": np.random.default_rng(children[0]),
        "riders": np.random.default_rng(children[1]),
        "customers": np.random.default_rng(children[2]),
        "orders": np.random.default_rng(children[3]),
        "issues": np.random.default_rng(children[4]),
    }

    dims = build_dimensions(config, rngs)
    truth_orders = build_orders(dims, config, rngs["orders"])
    truth = {**dims, "orders": truth_orders}

    dirty, defects = inject_defects(dims, truth_orders, config, rngs["issues"])

    files: dict[str, dict[str, Any]] = {}
    for table in TABLE_ORDER:
        serialised = _serialise(dirty[table], table)
        record = write_csv(serialised, raw_path / settings.files[table])
        files[table] = record
        if logger:
            logger.info("Wrote %s: %s rows, %s bytes", table, record["rows"], record["bytes"])

    for table in TABLE_ORDER:
        serialised = _serialise(truth[table], table)
        write_csv(serialised, reference_path / settings.reference_files[f"{table}_truth"])

    defect_frame = pd.DataFrame([record.to_dict() for record in defects])
    write_csv(defect_frame, reference_path / settings.reference_files["defect_manifest"])

    manifest = {
        "dataset": "food-delivery-analytics synthetic operational dataset",
        "data_classification": "SIMULATED - not real company data",
        "generator_version": str(config.get("version", "unknown")),
        "package_version": __version__,
        "seed": run_seed,
        "created_at": utc_now(),
        "date_range": config["date_range"],
        "parameters": {
            "target_orders": int(config["target_orders"]),
            "restaurants": int(config["dimensions"]["restaurants"]),
            "riders": int(config["dimensions"]["riders"]),
            "customers": int(config["dimensions"]["customers"]),
            "cities": list(config["cities"]),
        },
        "tables": files,
        "ground_truth": {
            table: settings.reference_files[f"{table}_truth"] for table in TABLE_ORDER
        },
        "defects": [record.to_dict() for record in defects],
        "row_count_sum": int(sum(record["rows"] for record in files.values())),
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
    }
    manifest_path = write_json(manifest, raw_path / "MANIFEST.json")

    if write_sample and sample_dir is not None:
        _write_sample(settings, dirty, sample_dir, logger)

    return BuildResult(
        seed=run_seed,
        raw_dir=raw_path,
        reference_dir=reference_path,
        tables=dirty,
        truth=truth,
        defects=defects,
        files=files,
        manifest_path=manifest_path,
    )


def _write_sample(
    settings: Any, tables: dict[str, pd.DataFrame], sample_dir: Path, logger: Any | None
) -> None:
    """Write a small committed sample so the project runs without a full build."""
    ensure_dir(sample_dir)
    rows = settings.sample_rows
    orders = tables["orders"].head(rows)
    write_csv(_serialise(orders, "orders"), sample_dir / "orders_sample.csv")
    for table in ("restaurants", "riders", "customers", "zones", "calendar"):
        write_csv(_serialise(tables[table], table), sample_dir / f"{table}_sample.csv")
    if logger:
        logger.info("Wrote %s-row quickstart sample to %s", len(orders), sample_dir)
