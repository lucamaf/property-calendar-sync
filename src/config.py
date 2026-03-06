"""Configuration management with environment variables and config files."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from logger import get_logger

logger = get_logger(__name__)


@dataclass
class ScraperConfig:
    headless: bool = True
    page_load_timeout: int = 30
    implicit_wait: int = 10
    max_retries: int = 3


@dataclass
class EventMappingConfig:
    source_title_prefix: str = "[Unikvacation] "
    include_description: bool = True
    include_location: bool = True
    default_color_id: str = "2"


@dataclass
class SchedulerConfig:
    timezone: str = "UTC"
    misfire_grace_time: int = 300
    coalesce: bool = True


@dataclass
class AppConfig:
    # Unikvacation credentials
    unik_username: str = ""
    unik_password: str = ""

    # Google API settings
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8080/"
    google_calendar_id: str = "primary"
    google_credentials_file: str = "credentials.json"
    token_path: str = "token.json"

    # Application settings
    sync_interval_minutes: int = 60
    log_level: str = "INFO"
    dry_run: bool = False

    # Sub-configs
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    event_mapping: EventMappingConfig = field(default_factory=EventMappingConfig)
    scheduler: SchedulerConfig = field(default_factory=SchedulerConfig)


def load_config(config_file: Optional[str] = None, env_file: Optional[str] = None) -> AppConfig:
    """Load application configuration from environment variables and optional JSON file.

    Priority (highest to lowest):
    1. Environment variables
    2. JSON config file
    3. Default values

    Args:
        config_file: Path to JSON config file. Defaults to ``config.json`` in CWD.
        env_file: Path to .env file. Defaults to ``.env`` in CWD.

    Returns:
        Populated :class:`AppConfig` instance.
    """
    # Load .env file if present
    _env_path = env_file or ".env"
    if Path(_env_path).exists():
        load_dotenv(_env_path)
        logger.debug("Loaded environment variables from %s", _env_path)

    # Start with defaults
    cfg = AppConfig()

    # Apply JSON config file (lower priority than env vars)
    _config_path = config_file or "config.json"
    if Path(_config_path).exists():
        cfg = _apply_json_config(cfg, _config_path)

    # Apply environment variables (highest priority)
    cfg = _apply_env_vars(cfg)

    _validate_config(cfg)
    return cfg


def _apply_json_config(cfg: AppConfig, path: str) -> AppConfig:
    """Merge settings from a JSON file into *cfg*."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data: dict = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config file %s: %s", path, exc)
        return cfg

    cfg.sync_interval_minutes = data.get("sync_interval_minutes", cfg.sync_interval_minutes)
    cfg.dry_run = data.get("dry_run", cfg.dry_run)
    cfg.log_level = data.get("log_level", cfg.log_level)
    cfg.token_path = data.get("token_path", cfg.token_path)
    cfg.google_calendar_id = data.get("google_calendar_id", cfg.google_calendar_id)

    if "event_mapping" in data:
        em = data["event_mapping"]
        cfg.event_mapping.source_title_prefix = em.get(
            "source_title_prefix", cfg.event_mapping.source_title_prefix
        )
        cfg.event_mapping.include_description = em.get(
            "include_description", cfg.event_mapping.include_description
        )
        cfg.event_mapping.include_location = em.get(
            "include_location", cfg.event_mapping.include_location
        )
        cfg.event_mapping.default_color_id = em.get(
            "default_color_id", cfg.event_mapping.default_color_id
        )

    if "scraper" in data:
        sc = data["scraper"]
        cfg.scraper.headless = sc.get("headless", cfg.scraper.headless)
        cfg.scraper.page_load_timeout = sc.get("page_load_timeout", cfg.scraper.page_load_timeout)
        cfg.scraper.implicit_wait = sc.get("implicit_wait", cfg.scraper.implicit_wait)
        cfg.scraper.max_retries = sc.get("max_retries", cfg.scraper.max_retries)

    if "scheduler" in data:
        sh = data["scheduler"]
        cfg.scheduler.timezone = sh.get("timezone", cfg.scheduler.timezone)
        cfg.scheduler.misfire_grace_time = sh.get(
            "misfire_grace_time", cfg.scheduler.misfire_grace_time
        )
        cfg.scheduler.coalesce = sh.get("coalesce", cfg.scheduler.coalesce)

    logger.debug("Applied JSON config from %s", path)
    return cfg


def _apply_env_vars(cfg: AppConfig) -> AppConfig:
    """Override config values with environment variables."""

    def _bool(val: str) -> bool:
        return val.strip().lower() in ("1", "true", "yes")

    if os.environ.get("UNIK_USERNAME"):
        cfg.unik_username = os.environ["UNIK_USERNAME"]
    if os.environ.get("UNIK_PASSWORD"):
        cfg.unik_password = os.environ["UNIK_PASSWORD"]

    if os.environ.get("GOOGLE_CLIENT_ID"):
        cfg.google_client_id = os.environ["GOOGLE_CLIENT_ID"]
    if os.environ.get("GOOGLE_CLIENT_SECRET"):
        cfg.google_client_secret = os.environ["GOOGLE_CLIENT_SECRET"]
    if os.environ.get("GOOGLE_REDIRECT_URI"):
        cfg.google_redirect_uri = os.environ["GOOGLE_REDIRECT_URI"]
    if os.environ.get("GOOGLE_CALENDAR_ID"):
        cfg.google_calendar_id = os.environ["GOOGLE_CALENDAR_ID"]
    if os.environ.get("GOOGLE_CREDENTIALS_FILE"):
        cfg.google_credentials_file = os.environ["GOOGLE_CREDENTIALS_FILE"]
    if os.environ.get("TOKEN_PATH"):
        cfg.token_path = os.environ["TOKEN_PATH"]

    if os.environ.get("SYNC_INTERVAL_MINUTES"):
        cfg.sync_interval_minutes = int(os.environ["SYNC_INTERVAL_MINUTES"])
    if os.environ.get("LOG_LEVEL"):
        cfg.log_level = os.environ["LOG_LEVEL"]
    if os.environ.get("DRY_RUN"):
        cfg.dry_run = _bool(os.environ["DRY_RUN"])

    return cfg


def _validate_config(cfg: AppConfig) -> None:
    """Log warnings for missing required credentials."""
    missing = []
    if not cfg.unik_username:
        missing.append("UNIK_USERNAME")
    if not cfg.unik_password:
        missing.append("UNIK_PASSWORD")
    if not cfg.google_client_id and not Path(cfg.google_credentials_file).exists():
        missing.append("GOOGLE_CLIENT_ID / GOOGLE_CREDENTIALS_FILE")
    if not cfg.google_client_secret and not Path(cfg.google_credentials_file).exists():
        missing.append("GOOGLE_CLIENT_SECRET")

    if missing:
        logger.warning(
            "Missing configuration values: %s. "
            "Set them in your .env file or as environment variables.",
            ", ".join(missing),
        )
