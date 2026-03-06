"""Unit tests for the Unikvacation web scraper."""

import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

SRC_DIR = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from scraper import PropertyEvent, UnikVacationScraper


class TestPropertyEvent:
    """Tests for the PropertyEvent dataclass."""

    def test_equality_by_event_id(self):
        event_a = PropertyEvent(
            event_id="abc",
            title="A",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        event_b = PropertyEvent(
            event_id="abc",
            title="Different title",
            start_date=datetime(2024, 2, 1),
            end_date=datetime(2024, 2, 2),
        )
        assert event_a == event_b

    def test_inequality_different_ids(self):
        event_a = PropertyEvent(
            event_id="abc",
            title="A",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        event_b = PropertyEvent(
            event_id="xyz",
            title="A",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        assert event_a != event_b

    def test_hashable(self):
        event = PropertyEvent(
            event_id="evt-123",
            title="Test",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        event_set = {event}
        assert len(event_set) == 1

    def test_set_deduplication(self):
        event_a = PropertyEvent(
            event_id="dup",
            title="A",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        event_b = PropertyEvent(
            event_id="dup",
            title="B",
            start_date=datetime(2024, 2, 1),
            end_date=datetime(2024, 2, 2),
        )
        event_set = {event_a, event_b}
        assert len(event_set) == 1

    def test_default_extra_is_empty_dict(self):
        event = PropertyEvent(
            event_id="e1",
            title="T",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 2),
        )
        assert event.extra == {}


class TestDateParsing:
    """Tests for UnikVacationScraper._parse_date static method."""

    @pytest.mark.parametrize(
        "date_str, expected",
        [
            ("2024-06-01T14:00:00", datetime(2024, 6, 1, 14, 0, 0)),
            ("2024-06-01T14:00", datetime(2024, 6, 1, 14, 0, 0)),
            ("2024-06-01 14:00:00", datetime(2024, 6, 1, 14, 0, 0)),
            ("2024-06-01 14:00", datetime(2024, 6, 1, 14, 0, 0)),
            ("2024-06-01", datetime(2024, 6, 1, 0, 0, 0)),
            ("01/06/2024 14:00", datetime(2024, 6, 1, 14, 0, 0)),
            ("01/06/2024", datetime(2024, 6, 1, 0, 0, 0)),
            ("06/01/2024", datetime(2024, 1, 6, 0, 0, 0)),
            ("01-06-2024", datetime(2024, 6, 1, 0, 0, 0)),
        ],
    )
    def test_valid_formats(self, date_str, expected):
        result = UnikVacationScraper._parse_date(date_str)
        assert result == expected

    def test_invalid_returns_none(self):
        result = UnikVacationScraper._parse_date("not-a-date")
        assert result is None

    def test_empty_string_returns_none(self):
        result = UnikVacationScraper._parse_date("")
        assert result is None

    def test_whitespace_stripped(self):
        result = UnikVacationScraper._parse_date("  2024-06-01  ")
        assert result == datetime(2024, 6, 1)


class TestUnikVacationScraperInit:
    """Tests for scraper initialisation."""

    def test_init_stores_config(self, app_config):
        scraper = UnikVacationScraper(app_config)
        assert scraper.config is app_config
        assert scraper._driver is None

    def test_parse_event_element_returns_none_for_empty_text(self, app_config):
        scraper = UnikVacationScraper(app_config)

        mock_element = MagicMock()
        mock_element.text = ""
        mock_element.get_attribute.return_value = None

        result = scraper._parse_event_element(mock_element)
        assert result is None

    def test_extract_text_returns_empty_when_no_match(self, app_config):
        from selenium.common.exceptions import NoSuchElementException

        scraper = UnikVacationScraper(app_config)
        mock_element = MagicMock()
        mock_element.find_element.side_effect = NoSuchElementException

        result = scraper._extract_text(mock_element, [".nonexistent"])
        assert result == ""

    def test_extract_text_returns_first_match(self, app_config):
        scraper = UnikVacationScraper(app_config)

        child_mock = MagicMock()
        child_mock.text = "Found Text"

        mock_element = MagicMock()
        mock_element.find_element.return_value = child_mock

        result = scraper._extract_text(mock_element, [".selector"])
        assert result == "Found Text"

    def test_quit_driver_handles_no_driver(self, app_config):
        scraper = UnikVacationScraper(app_config)
        scraper._driver = None
        # Should not raise
        scraper._quit_driver()

    def test_quit_driver_calls_quit(self, app_config):
        from selenium.common.exceptions import WebDriverException

        scraper = UnikVacationScraper(app_config)
        mock_driver = MagicMock()
        scraper._driver = mock_driver
        scraper._quit_driver()
        mock_driver.quit.assert_called_once()
        assert scraper._driver is None

    def test_parse_event_element_missing_dates_returns_none(self, app_config):
        """Element with text but unparseable dates should return None."""
        scraper = UnikVacationScraper(app_config)

        mock_element = MagicMock()
        mock_element.text = "Some Booking"
        mock_element.get_attribute.return_value = None

        from selenium.common.exceptions import NoSuchElementException
        mock_element.find_element.side_effect = NoSuchElementException

        result = scraper._parse_event_element(mock_element)
        assert result is None

    def test_parse_event_element_with_data_attributes(self, app_config):
        """Element with valid data-start / data-end attributes should parse correctly."""
        scraper = UnikVacationScraper(app_config)

        from selenium.common.exceptions import NoSuchElementException

        mock_element = MagicMock()
        mock_element.text = "Test booking"

        def _get_attr(name):
            attrs = {
                "data-event-id": "booking-99",
                "data-start": "2024-08-10",
                "data-end": "2024-08-15",
            }
            return attrs.get(name)

        mock_element.get_attribute.side_effect = _get_attr
        mock_element.find_element.side_effect = NoSuchElementException

        result = scraper._parse_event_element(mock_element)
        assert result is not None
        assert result.event_id == "booking-99"
        assert result.start_date == datetime(2024, 8, 10)
        assert result.end_date == datetime(2024, 8, 15)
