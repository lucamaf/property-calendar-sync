"""Pytest configuration and shared fixtures."""

import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure the src directory is on sys.path so tests can import modules directly
SRC_DIR = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from config import AppConfig, EventMappingConfig, ScraperConfig, SchedulerConfig
from scraper import PropertyEvent


@pytest.fixture()
def app_config() -> AppConfig:
    """Return a minimal AppConfig suitable for unit tests."""
    cfg = AppConfig(
        unik_username="test@example.com",
        unik_password="testpassword",
        google_client_id="test-client-id",
        google_client_secret="test-secret",
        google_calendar_id="primary",
        token_path="/tmp/test_token.json",
        dry_run=True,
        log_level="DEBUG",
    )
    cfg.scraper = ScraperConfig(headless=True, page_load_timeout=10, implicit_wait=5, max_retries=1)
    cfg.event_mapping = EventMappingConfig(source_title_prefix="[Test] ")
    cfg.scheduler = SchedulerConfig(timezone="UTC")
    return cfg


@pytest.fixture()
def sample_event() -> PropertyEvent:
    """Return a sample PropertyEvent for tests."""
    return PropertyEvent(
        event_id="evt-001",
        title="Beach House Booking",
        start_date=datetime(2024, 6, 1, 14, 0),
        end_date=datetime(2024, 6, 8, 11, 0),
        location="123 Beach Rd, Seaside",
        description="Summer booking",
        guest_name="John Doe",
        property_name="Beach House",
        source_url="https://pro.unikvacation.com/my-properties",
    )


@pytest.fixture()
def sample_events(sample_event) -> list:
    """Return a list of sample PropertyEvent objects."""
    event2 = PropertyEvent(
        event_id="evt-002",
        title="Mountain Cabin Stay",
        start_date=datetime(2024, 7, 15, 15, 0),
        end_date=datetime(2024, 7, 22, 10, 0),
        location="456 Mountain Way",
        description="Summer cabin rental",
        guest_name="Jane Smith",
        property_name="Mountain Cabin",
        source_url="https://pro.unikvacation.com/my-properties",
    )
    return [sample_event, event2]


@pytest.fixture()
def mock_gcal_service():
    """Return a mock Google Calendar service object."""
    service = MagicMock()

    # Default: empty list of existing events
    service.events.return_value.list.return_value.execute.return_value = {
        "items": [],
        "nextPageToken": None,
    }
    service.events.return_value.insert.return_value.execute.return_value = {
        "id": "gcal-event-id-123",
        "summary": "Test Event",
    }
    service.events.return_value.update.return_value.execute.return_value = {
        "id": "gcal-event-id-123",
        "summary": "Updated Event",
    }
    service.events.return_value.delete.return_value.execute.return_value = {}

    return service
