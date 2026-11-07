"""Logging setup shared by every CLI command.

Each run writes a timestamped log under ``reports/logs/`` in addition to the
console stream, so a reviewer can audit what a pipeline run did without
re-running it. Every line carries the run id, which is also in the file name, so
lines from concurrent runs can be separated and a reported failure can be traced
back to exactly one invocation.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path

LOGGER_NAME = "fooddelivery"
_LOG_FORMAT = "%(asctime)s | %(run_id)s | %(levelname)-7s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class _RunIdFilter(logging.Filter):
    """Attach the current run id to every record."""

    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        return True


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a namespaced logger for a module."""
    return logging.getLogger(LOGGER_NAME if name is None else f"{LOGGER_NAME}.{name}")


def configure_run_logging(
    log_dir: Path, command: str, level: int = logging.INFO
) -> tuple[logging.Logger, Path]:
    """Configure console + file logging for a CLI invocation.

    Returns the root project logger and the path of the log file.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    run_id = uuid.uuid4().hex[:8]
    log_path = log_dir / f"pipeline_{stamp}_{command}_{run_id}.log"

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)
    run_filter = _RunIdFilter(run_id)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(run_filter)
    logger.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(run_filter)
    logger.addHandler(console)

    logger.propagate = False
    logger.debug("Logging initialised for command %r (run %s)", command, run_id)
    return logger, log_path
