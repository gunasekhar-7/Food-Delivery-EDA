"""Logging setup shared by every CLI command.

Each run writes a timestamped log under ``reports/logs/`` in addition to the
console stream, so that a reviewer can audit what a pipeline run did without
re-running it.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

LOGGER_NAME = "fooddelivery"
_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a namespaced logger for a module."""
    return logging.getLogger(LOGGER_NAME if name is None else f"{LOGGER_NAME}.{name}")


def configure_run_logging(log_dir: Path, command: str, level: int = logging.INFO) -> tuple[logging.Logger, Path]:
    """Configure console + file logging for a CLI invocation.

    Returns the root project logger and the path of the log file.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    log_path = log_dir / f"pipeline_{stamp}_{command}.log"

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    logger.propagate = False
    logger.debug("Logging initialised for command %r", command)
    return logger, log_path
