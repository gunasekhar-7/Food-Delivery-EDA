"""Filesystem, hashing and run-manifest helpers.

The manifest is the audit trail for the project: every generated file is
recorded with its row count, byte size and SHA-256 digest, so a reviewer (or a
test) can prove that the dataset in front of them is the one the config
describes.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pandas as pd

from fooddelivery import __version__


def ensure_dir(path: Path) -> Path:
    """Create ``path`` (and parents) and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _temp_path(path: Path) -> Path:
    """Sibling temporary path, so the final rename stays on one filesystem."""
    return path.with_name(f".{path.name}.tmp")


def write_csv(df: pd.DataFrame, path: Path) -> dict[str, Any]:
    """Write a dataframe as UTF-8 CSV atomically and return its file record.

    The file is written to a sibling temporary path and renamed into place, so an
    interrupted run cannot leave a half-written table that looks complete.
    """
    ensure_dir(path.parent)
    temp = _temp_path(path)
    df.to_csv(temp, index=False, encoding="utf-8", lineterminator="\n")
    os.replace(temp, path)
    return {
        "path": path.as_posix(),
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def write_parquet(df: pd.DataFrame, path: Path) -> dict[str, Any]:
    """Write a typed Parquet table atomically and return its file record.

    Parquet keeps dtypes (datetimes, nullable integers, booleans) that a CSV
    loses, so downstream readers do not have to re-infer them.
    """
    ensure_dir(path.parent)
    temp = _temp_path(path)
    df.to_parquet(temp, index=False)
    os.replace(temp, path)
    return {
        "path": path.as_posix(),
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def read_csv(path: Path, **kwargs: Any) -> pd.DataFrame:
    """Read a CSV as UTF-8, raising a clear error when it is absent."""
    if not path.is_file():
        raise FileNotFoundError(f"Expected dataset file is missing: {path}")
    return pd.read_csv(path, encoding="utf-8", **kwargs)


def write_json(payload: dict[str, Any], path: Path) -> Path:
    """Write an indented, sorted JSON document."""
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    return path


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON document."""
    if not path.is_file():
        raise FileNotFoundError(f"Expected metadata file is missing: {path}")
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_datetime(series: pd.Series, fmt: str = "%Y-%m-%d %H:%M:%S") -> pd.Series:
    """Format a datetime column as fixed-width strings (NaT becomes empty)."""
    return series.dt.strftime(fmt).fillna("")


@dataclass
class RunManifest:
    """Records what one CLI invocation did, for auditability."""

    command: str
    seed: int | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    status: str = "ok"
    exit_code: int = 0
    error: str | None = None
    started_at: str = field(default_factory=utc_now)

    def finish(self) -> dict[str, Any]:
        """Return the manifest payload with timing and environment details."""
        return {
            "command": self.command,
            "package_version": __version__,
            "started_at": self.started_at,
            "finished_at": utc_now(),
            "seed": self.seed,
            "parameters": self.parameters,
            "outputs": self.outputs,
            "notes": self.notes,
            "status": self.status,
            "exit_code": self.exit_code,
            "error": self.error,
            "environment": {
                "python": sys.version.split()[0],
                "pandas": pd.__version__,
                "platform": platform.platform(),
            },
        }

    def write(self, log_dir: Path, label: str) -> Path:
        """Persist the manifest next to the run logs."""
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S_%f")
        target = log_dir / f"run_{stamp}_{label}.json"
        counter = 1
        while target.exists():
            target = log_dir / f"run_{stamp}_{counter:02d}_{label}.json"
            counter += 1
        return write_json(self.finish(), target)
