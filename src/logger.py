"""Centralized logging configuration with colored output."""

import logging
import sys
from typing import Optional

try:
    import colorlog
    _HAS_COLORLOG = True
except ImportError:
    _HAS_COLORLOG = False


def get_logger(name: str, level: Optional[str] = None) -> logging.Logger:
    """Get a logger instance with the given name.

    Args:
        name: Logger name (typically __name__).
        level: Optional log level string (DEBUG, INFO, WARNING, ERROR, CRITICAL).

    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        _configure_logger(logger, level)
    elif level:
        logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging for the application.

    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove existing handlers to avoid duplicate output
    root_logger.handlers.clear()

    handler = _build_handler(numeric_level)
    root_logger.addHandler(handler)

    # Silence noisy third-party loggers
    for noisy in ("selenium", "urllib3", "googleapiclient", "google.auth"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _configure_logger(logger: logging.Logger, level: Optional[str]) -> None:
    numeric_level = getattr(logging, (level or "INFO").upper(), logging.INFO)
    logger.setLevel(numeric_level)
    handler = _build_handler(numeric_level)
    logger.addHandler(handler)
    logger.propagate = False


def _build_handler(level: int) -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(_build_formatter())
    return handler


def _build_formatter() -> logging.Formatter:
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    if _HAS_COLORLOG:
        log_colors = {
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "bold_red",
        }
        return colorlog.ColoredFormatter(
            "%(asctime)s [%(log_color)s%(levelname)s%(reset)s] %(name)s: %(message)s",
            datefmt=datefmt,
            log_colors=log_colors,
        )

    return logging.Formatter(fmt, datefmt=datefmt)
