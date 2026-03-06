"""Selenium-based web scraper for Unikvacation property events."""

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
import os
from pathlib import Path

from config import AppConfig
from logger import get_logger

logger = get_logger(__name__)

UNIK_BASE_URL = "https://pro.unikvacation.com"
UNIK_LOGIN_URL = f"{UNIK_BASE_URL}/login"
UNIK_PROPERTIES_URL = f"{UNIK_BASE_URL}/my-properties"


@dataclass
class PropertyEvent:
    """Represents a single property booking/event from Unikvacation."""

    event_id: str
    title: str
    start_date: datetime
    end_date: datetime
    location: str = ""
    description: str = ""
    guest_name: str = ""
    property_name: str = ""
    source_url: str = ""
    extra: dict = field(default_factory=dict)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PropertyEvent):
            return NotImplemented
        return self.event_id == other.event_id

    def __hash__(self) -> int:
        return hash(self.event_id)


class UnikVacationScraper:
    """Scrapes booking events from the Unikvacation property management portal."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._driver: Optional[webdriver.Chrome] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_events(self) -> List[PropertyEvent]:
        """Login to Unikvacation and return all property events.

        Returns:
            List of :class:`PropertyEvent` instances.

        Raises:
            WebDriverException: If the browser cannot be controlled.
            ValueError: If login fails.
        """
        try:
            self._start_driver()
            self._login()
            events = self._scrape_events()
            logger.info("Scraped %d events from Unikvacation", len(events))
            return events
        except Exception:
            logger.exception("Error scraping Unikvacation events")
            raise
        finally:
            self._quit_driver()

    # ------------------------------------------------------------------
    # Driver lifecycle
    # ------------------------------------------------------------------

    def _start_driver(self) -> None:
        options = Options()
        if self.config.scraper.headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")

        # webdriver-manager may sometimes return a non-executable file
        # (e.g. a NOTICE file) when selecting the install path. Resolve
        # the actual chromedriver binary in the same directory and ensure
        # it is executable.
        install_path = ChromeDriverManager().install()
        driver_path = install_path
        try:
            if not os.access(driver_path, os.X_OK) or Path(driver_path).name.lower() != "chromedriver":
                parent = Path(driver_path).parent
                # prefer a file named exactly 'chromedriver'
                candidate = parent / "chromedriver"
                if candidate.exists():
                    driver_path = str(candidate)
                else:
                    # fallback: pick any executable file in the folder
                    for p in parent.iterdir():
                        if p.is_file() and os.access(p, os.X_OK):
                            driver_path = str(p)
                            break
                # ensure executable bit
                try:
                    os.chmod(driver_path, 0o755)
                except Exception:
                    pass
        except Exception:
            # keep original install_path if resolution fails
            driver_path = install_path

        service = Service(driver_path)
        self._driver = webdriver.Chrome(service=service, options=options)
        self._driver.set_page_load_timeout(self.config.scraper.page_load_timeout)
        self._driver.implicitly_wait(self.config.scraper.implicit_wait)
        logger.debug("Chrome WebDriver started")

    def _quit_driver(self) -> None:
        if self._driver:
            try:
                self._driver.quit()
            except WebDriverException:
                pass
            finally:
                self._driver = None
            logger.debug("Chrome WebDriver stopped")

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def _login(self) -> None:
        assert self._driver is not None
        logger.info("Logging in to Unikvacation as %s", self.config.unik_username)
        self._driver.get(UNIK_LOGIN_URL)

        wait = WebDriverWait(self._driver, self.config.scraper.page_load_timeout)

        # Fill in username
        username_field = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='email'], input[name='email'], input[name='username'], #username, #email"))
        )
        username_field.clear()
        username_field.send_keys(self.config.unik_username)

        # Fill in password
        password_field = self._driver.find_element(
            By.CSS_SELECTOR, "input[type='password'], input[name='password'], #password"
        )
        password_field.clear()
        password_field.send_keys(self.config.unik_password)

        # Submit login form
        submit_btn = self._driver.find_element(
            By.CSS_SELECTOR, "button[type='submit'], input[type='submit'], .login-btn, .btn-login"
        )
        submit_btn.click()

        # Wait for post-login page (dashboard or properties page)
        try:
            wait.until(EC.url_changes(UNIK_LOGIN_URL))
        except TimeoutException:
            pass

        current_url = self._driver.current_url
        if "login" in current_url.lower():
            raise ValueError(
                "Login failed – still on the login page. "
                "Please check UNIK_USERNAME and UNIK_PASSWORD."
            )
        logger.info("Login successful, current URL: %s", current_url)

    # ------------------------------------------------------------------
    # Event scraping
    # ------------------------------------------------------------------

    def _scrape_events(self) -> List[PropertyEvent]:
        assert self._driver is not None
        logger.info("Navigating to properties page: %s", UNIK_PROPERTIES_URL)
        self._driver.get(UNIK_PROPERTIES_URL)

        # Wait for JS-rendered property elements to appear (poll until timeout)
        deadline = time.time() + self.config.scraper.page_load_timeout
        properties = []
        while time.time() < deadline:
            properties = self._find_properties()
            if properties:
                break
            time.sleep(0.5)
        if not properties:
            logger.warning("No property cards found on the page")

        events: List[PropertyEvent] = []

        if not properties:
            # nothing to parse
            return events

        for prop_element in properties:
            prop_events = self._extract_events_from_property(prop_element)
            events.extend(prop_events)

        return events

    def _find_properties(self):
        """Locate property container elements on the page."""
        assert self._driver is not None
        # include broad class-substring matches to handle obfuscated / css-modules
        selectors = [
            ".property-card",
            ".property-item",
            "[data-property-id]",
            ".booking-row",
            ".event-row",
            "tr[data-event]",
            ".calendar-event",
            "[class*='property']",  # matches propertyList-*, propertyImage-*, etc.
            "[class*='propertyList']",
            ".root-0-2-412[role='button']",  # observed clickable item wrapper in example
            ".contentWrapper-0-2-423",
            ".content-0-2-413",
        ]
        for selector in selectors:
            elements = self._driver.find_elements(By.CSS_SELECTOR, selector)
            if elements:
                logger.debug("Found %d property elements using selector '%s'", len(elements), selector)
                return elements

        # Fallback: look for table rows with date-like content
        rows = self._driver.find_elements(By.CSS_SELECTOR, "table tbody tr")
        if rows:
            logger.debug("Found %d table rows as fallback", len(rows))
            return rows

        return []

    def _extract_events_from_property(self, element) -> List[PropertyEvent]:
        """Extract booking events from a single property element."""
        events: List[PropertyEvent] = []
        try:
            event = self._parse_event_element(element)
            if event:
                events.append(event)
        except Exception as exc:
            logger.debug("Could not parse event element: %s", exc)
        return events

    def _parse_event_element(self, element) -> Optional[PropertyEvent]:
        """Parse a single event/row element into a PropertyEvent."""
        text = element.text.strip()
        if not text:
            return None

        # Attempt to extract key fields using common attribute patterns
        event_id = (
            element.get_attribute("data-event-id")
            or element.get_attribute("data-id")
            or element.get_attribute("id")
            or str(hash(text))
        )

        title = self._extract_text(element, [".event-title", ".booking-title", "h3", "h4", "td:first-child", ".title"])
        property_name = self._extract_text(element, [".property-name", ".prop-name", "[data-property]"])
        guest_name = self._extract_text(element, [".guest-name", ".client-name", "[data-guest]"])
        location = self._extract_text(element, [".location", ".address", "[data-location]"])
        description = self._extract_text(element, [".description", ".notes", "[data-description]"])

        start_str = (
            element.get_attribute("data-start")
            or element.get_attribute("data-checkin")
            or self._extract_text(element, [".start-date", ".checkin", "[data-date]", "td:nth-child(2)"])
        )
        end_str = (
            element.get_attribute("data-end")
            or element.get_attribute("data-checkout")
            or self._extract_text(element, [".end-date", ".checkout", "[data-checkout]", "td:nth-child(3)"])
        )

        start_date = self._parse_date(start_str) if start_str else None
        end_date = self._parse_date(end_str) if end_str else None

        if start_date is None or end_date is None:
            logger.debug("Skipping element with unparseable dates: start=%s, end=%s", start_str, end_str)
            return None

        if not title:
            title = guest_name or property_name or "Booking"

        return PropertyEvent(
            event_id=event_id,
            title=title,
            start_date=start_date,
            end_date=end_date,
            location=location,
            description=description,
            guest_name=guest_name,
            property_name=property_name,
            source_url=UNIK_PROPERTIES_URL,
        )

    def _extract_text(self, element, selectors: List[str]) -> str:
        """Try each CSS selector and return the first non-empty text found."""
        for selector in selectors:
            try:
                child = element.find_element(By.CSS_SELECTOR, selector)
                text = child.text.strip()
                if text:
                    return text
            except NoSuchElementException:
                continue
        return ""

    @staticmethod
    def _parse_date(date_str: str) -> Optional[datetime]:
        """Parse a date string in common formats."""
        if not date_str:
            return None
        formats = [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%d-%m-%Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue
        logger.debug("Could not parse date string: '%s'", date_str)
        return None
