"""Repository hygiene checks that keep the deliverable professional."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from fooddelivery import config as config_module
from fooddelivery.config import load_generation_config, load_settings, project_root

ROOT = project_root()


def test_configured_paths_resolve_under_project() -> None:
    settings = load_settings()
    for name, path in settings.paths.items():
        assert Path(path).is_absolute(), f"path {name} is not absolute"
        assert str(path).startswith(str(ROOT)), f"path {name} escapes the project root"


def test_every_table_has_a_configured_filename() -> None:
    settings = load_settings()
    for table in settings.tables:
        assert settings.files[table].endswith(".csv")
        assert settings.table_path(table, "raw").name == settings.files[table]


def test_gitignore_excludes_generated_data() -> None:
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("data/raw/", "data/processed/", ".venv/", ".pytest_cache/"):
        assert pattern in content, f"{pattern} is not ignored"


def test_requirements_are_pinned() -> None:
    lines = [
        line.strip()
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert lines, "requirements.txt is empty"
    for line in lines:
        assert "==" in line, f"dependency is not pinned: {line}"


def test_generation_config_declares_assumptions() -> None:
    cfg = load_generation_config()
    assert cfg["seed"] == 42
    assert cfg["date_range"]["start"] < cfg["date_range"]["end"]
    assert cfg["target_orders"] >= 40_000
    assert set(cfg["quality_injection"]) >= {
        "exact_duplicate_rate",
        "timestamp_mixed_format_rate",
        "rating_invalid_rate",
        "monetary_format_rate",
    }


def test_package_metadata_matches_runtime_contract() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = metadata["project"]
    dependencies = " ".join(project["dependencies"]).lower()
    for package in ("pyarrow", "matplotlib", "seaborn"):
        assert package in dependencies, f"missing runtime dependency: {package}"
    assert project["requires-python"] == ">=3.11"


def test_required_documentation_exists() -> None:
    required = [
        "README.md",
        "LICENSE",
        "docs/PROJECT_REQUIREMENTS.md",
        "docs/DATA_MODEL.md",
        "docs/DATA_DICTIONARY.md",
        "docs/DATA_GENERATION.md",
        "docs/PROJECT_STATE.md",
        "docs/CLEANING_METHODOLOGY.md",
        "docs/EDA_METHODOLOGY.md",
        "docs/INSIGHTS_METHODOLOGY.md",
        "docs/DASHBOARD_METHODOLOGY.md",
        "docs/OPERATIONS.md",
        "docs/OPERATIONAL_VALIDATION.md",
        "docs/adr/0001-dataset-strategy.md",
    ]
    missing = [name for name in required if not (ROOT / name).is_file()]
    assert missing == [], f"missing documentation: {missing}"


def test_project_root_falls_back_to_cwd_for_non_editable_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FOODDELIVERY_ROOT", raising=False)
    monkeypatch.setattr(config_module, "_DEFAULT_ROOT", tmp_path / "site-packages")
    assert project_root() == Path.cwd().resolve()
