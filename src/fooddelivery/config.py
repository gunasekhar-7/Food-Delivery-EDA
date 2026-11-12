"""Configuration loading for the Food Delivery Analytics platform.

Every path and tunable lives in ``config/*.yaml``; nothing is hard-coded in the
Python modules. This keeps the project reproducible on another machine and lets
a reviewer change a parameter without touching code.

Typical use::

    from fooddelivery.config import load_settings, load_generation_config

    settings = load_settings()
    raw_dir = settings.paths["raw"]
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_PACKAGE_FILE = Path(__file__).resolve()
_DEFAULT_ROOT = _PACKAGE_FILE.parents[2]

_ENV_ROOT = "FOODDELIVERY_ROOT"


class ConfigError(RuntimeError):
    """Raised when a configuration file is missing or malformed."""


def project_root() -> Path:
    """Return the repository root, honouring the ``FOODDELIVERY_ROOT`` override."""
    override = os.environ.get(_ENV_ROOT)
    root = Path(override).resolve() if override else _DEFAULT_ROOT
    if not override and not (root / "config").is_dir() and (Path.cwd() / "config").is_dir():
        root = Path.cwd().resolve()
    if not (root / "config").is_dir():
        raise ConfigError(
            f"Could not locate the project config directory under {root!r}. "
            f"Set {_ENV_ROOT} to the repository root."
        )
    return root


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"Configuration file not found: {path}")
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except yaml.YAMLError as exc:  # pragma: no cover - defensive
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Expected a mapping at the top level of {path}")
    return data


@lru_cache(maxsize=8)
def load_yaml(name: str) -> dict[str, Any]:
    """Load ``config/<name>.yaml`` and cache the parsed mapping."""
    return _read_yaml(project_root() / "config" / f"{name}.yaml")


@dataclass(frozen=True)
class Settings:
    """Resolved, typed view over ``config/settings.yaml``."""

    root: Path
    paths: dict[str, Path]
    files: dict[str, str]
    reference_files: dict[str, str]
    tables: tuple[str, ...]
    sample_rows: int

    def path(self, name: str) -> Path:
        """Resolve a named path from the ``paths`` block."""
        try:
            return self.paths[name]
        except KeyError as exc:
            raise ConfigError(f"Unknown path key: {name!r}") from exc

    def table_path(self, table: str, layer: str = "raw") -> Path:
        """Return the file path for ``table`` in the given layer."""
        try:
            filename = self.files[table]
        except KeyError as exc:
            raise ConfigError(f"Unknown table: {table!r}") from exc
        return self.path(layer) / filename

    def reference_path(self, key: str) -> Path:
        """Return the path of a ground-truth / audit artefact."""
        try:
            filename = self.reference_files[key]
        except KeyError as exc:
            raise ConfigError(f"Unknown reference file key: {key!r}") from exc
        return self.path("reference") / filename


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """Load and cache the resolved project settings."""
    raw = load_yaml("settings")
    root = project_root()
    paths = {
        key: (root / value).resolve() if not Path(value).is_absolute() else Path(value)
        for key, value in raw["paths"].items()
    }
    return Settings(
        root=root,
        paths=paths,
        files=dict(raw["files"]),
        reference_files=dict(raw.get("reference_files", {})),
        tables=tuple(raw["tables"]),
        sample_rows=int(raw["run"]["sample_rows"]),
    )


def load_generation_config() -> dict[str, Any]:
    """Load the simulation parameters (seed, volumes, defect rates)."""
    return load_yaml("generation")


def load_schema() -> dict[str, Any]:
    """Load the canonical data contract."""
    return load_yaml("schema")


def load_cleaning_config() -> dict[str, Any]:
    """Load cleaning rules: bounds, assumptions and the missing-value policy."""
    return load_yaml("cleaning")
