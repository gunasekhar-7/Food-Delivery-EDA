"""Build the Streamlit launch command without importing Streamlit.

Keeping this module light lets the CLI and its tests resolve the app path and
environment overrides without starting a server.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from fooddelivery.visualization.data import EDA_ENV, INSIGHTS_ENV, PROCESSED_ENV

APP_PATH = Path(__file__).with_name("app.py")


def build_dashboard_command(
    port: int = 8501,
    address: str = "localhost",
    headless: bool = True,
    app_path: Path | None = None,
) -> list[str]:
    """Return the command that starts the dashboard."""
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path or APP_PATH),
        "--server.port",
        str(port),
        "--server.address",
        address,
        "--browser.gatherUsageStats",
        "false",
    ]
    if headless:
        command += ["--server.headless", "true"]
    return command


def dashboard_environment(
    processed_dir: Path | None = None,
    eda_metrics: Path | None = None,
    insights: Path | None = None,
    base: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return the environment for the Streamlit subprocess.

    The overrides let the CLI point the app at non-default directories without
    adding command-line parsing inside the Streamlit script.
    """
    env = dict(os.environ if base is None else base)
    if processed_dir is not None:
        env[PROCESSED_ENV] = str(processed_dir)
    if eda_metrics is not None:
        env[EDA_ENV] = str(eda_metrics)
    if insights is not None:
        env[INSIGHTS_ENV] = str(insights)
    return env
