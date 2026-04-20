"""
utils/logger.py — Loguru-based logging setup.
Import `logger` from here in every module.
"""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

import config


def setup_logger() -> None:
    """Configure Loguru sinks: console (rich colours) + rotating file."""
    logger.remove()  # Remove default sink

    # ── Console ───────────────────────────────────────────────────────────────
    logger.add(
        sys.stdout,
        level=config.LOG_LEVEL,
        colorize=True,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
    )

    # ── Rotating file ─────────────────────────────────────────────────────────
    log_file = config.LOG_DIR / "job_scraper_{time:YYYY-MM-DD}.log"
    logger.add(
        str(log_file),
        level="DEBUG",           # Always DEBUG in file for full diagnostics
        rotation="1 day",
        retention="14 days",
        compression="zip",
        encoding="utf-8",
        format=(
            "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} | {message}"
        ),
    )

    logger.info(f"Logger initialised — level={config.LOG_LEVEL}, log_dir={config.LOG_DIR}")


# Auto-configure on import
setup_logger()

__all__ = ["logger"]
