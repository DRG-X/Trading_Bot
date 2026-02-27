"""
logging_config.py
-----------------
Configures application-wide logging with a rotating file handler and a
console handler.  Call ``setup_logging()`` once at application start-up;
every module then obtains its logger via ``logging.getLogger(__name__)``.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
LOG_DIR: Path = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE: Path = LOG_DIR / "trading_bot.log"

LOG_FORMAT: str = (
    "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
)
DATE_FORMAT: str = "%Y-%m-%dT%H:%M:%S"

MAX_BYTES: int = 5 * 1024 * 1024   # 5 MB per file
BACKUP_COUNT: int = 5               # keep up to 5 rotated files


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def setup_logging(level: int = logging.DEBUG) -> None:
    """
    Initialise the root logger with:
    * A ``RotatingFileHandler`` writing to ``logs/trading_bot.log``.
    * A ``StreamHandler`` writing WARNING+ to *stderr* so the CLI stays clean.

    Safe to call multiple times — duplicate handlers are avoided.

    Args:
        level: The minimum severity captured by the file handler.
               Defaults to ``logging.DEBUG``.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()

    # Avoid adding duplicate handlers when the function is called more than once
    if root_logger.handlers:
        return

    root_logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT)

    # --- rotating file handler (all levels) ---
    file_handler = logging.handlers.RotatingFileHandler(
        filename=str(LOG_FILE),
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    # --- console handler (WARNING and above only) ---
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)


def get_logger(name: str) -> logging.Logger:
    """
    Convenience wrapper — returns a named logger.

    Args:
        name: Typically ``__name__`` of the calling module.

    Returns:
        A :class:`logging.Logger` instance.
    """
    return logging.getLogger(name)
