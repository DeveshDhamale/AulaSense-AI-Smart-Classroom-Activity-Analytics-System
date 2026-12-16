"""Centralized logging configuration for CLASSMATE AI."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from config import LOGS_DIR

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_configured = False


def setup_logging(log_dir: Optional[Path] = None, level: int = logging.INFO) -> Path:
    """Initialize application-wide rotating file and console logging."""
    global _configured
    target_dir = log_dir or LOGS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "classmate_ai.log"

    root_logger = logging.getLogger("classmate_ai")
    root_logger.setLevel(level)

    if not _configured:
        formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)

        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)
        root_logger.propagate = False
        _configured = True

    return log_file


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the classmate_ai namespace."""
    if not _configured:
        setup_logging()
    clean_name = name.replace("classmate_ai.", "")
    return logging.getLogger(f"classmate_ai.{clean_name}")
