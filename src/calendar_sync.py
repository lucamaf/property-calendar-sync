"""Google Calendar API integration with create, update, and delete capabilities."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import AppConfig
from logger import get_logger
from scraper import PropertyEvent

logger = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar"]

# Extended property key used to store the Unikvacation event ID on GCal events
_UNIK_ID_KEY = "unikvacation_event_id"
_UNIK_SOURCE_KEY = "unikvacation_source"


class GoogleCalendarSync:
    """Manages synchronisation between Unikvacation events and Google Calendar."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._service = None

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def authenticate(self) -> None:
        """Perform OAuth2 authentication and build the Calendar service."""
        creds = self._load_credentials()

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                logger.info("Refreshing expired Google OAuth token")
                creds.refresh(Request())
            else:
                creds = self._run_oauth_flow()
            self._save_credentials(creds)

        self._service = build("calendar", "v3", credentials=creds)
        logger.info("Google Calendar API authenticated successfully")

    def _load_credentials(self) -> Optional[Credentials]:
        token_path = Path(self.config.token_path)
        if token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
                logger.debug("Loaded credentials from %s", token_path)
                return creds
            except Exception as exc:
                logger.warning("Could not load token from %s: %s", token_path, exc)
        return None

    def _save_credentials(self, creds: Credentials) -> None:
        token_path = Path(self.config.token_path)
        try:
            token_path.write_text(creds.to_json())
            logger.debug("Saved credentials to %s", token_path)
        except OSError as exc:
            logger.warning("Could not save token to %s: %s", token_path, exc)

    def _run_oauth_flow(self) -> Credentials:
        """Run the interactive OAuth2 flow to obtain credentials."""
        client_config = self._build_client_config()
        flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
        creds = flow.run_local_server(port=0)
        return creds

    def _build_client_config(self) -> dict:
        """Build OAuth client config from credentials file or env vars."""
        creds_file = Path(self.config.google_credentials_file)
        if creds_file.exists():
            with open(creds_file, "r", encoding="utf-8") as fh:
                return json.load(fh)

        # Build config from individual env vars
        if not self.config.google_client_id or not self.config.google_client_secret:
            raise ValueError(
                "Google OAuth credentials not found. "
                "Provide GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET or a credentials.json file."
            )

        return {
            "installed": {
                "client_id": self.config.google_client_id,
                "client_secret": self.config.google_client_secret,
                "redirect_uris": [self.config.google_redirect_uri],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        }

    # ------------------------------------------------------------------
    # Sync
    # ------------------------------------------------------------------

    def sync_events(self, source_events: List[PropertyEvent]) -> Dict[str, int]:
        """Synchronise source_events with Google Calendar.

        Args:
            source_events: Events scraped from Unikvacation.

        Returns:
            Summary dict with counts of created, updated, deleted events.
        """
        if self._service is None:
            raise RuntimeError("Call authenticate() before sync_events()")

        stats = {"created": 0, "updated": 0, "deleted": 0, "skipped": 0}

        existing = self._fetch_existing_events()
        existing_by_unik_id: Dict[str, dict] = {
            ev["extendedProperties"]["private"][_UNIK_ID_KEY]: ev
            for ev in existing
            if ev.get("extendedProperties", {}).get("private", {}).get(_UNIK_ID_KEY)
        }

        source_ids = {ev.event_id for ev in source_events}

        # Create or update
        for event in source_events:
            gcal_event = existing_by_unik_id.get(event.event_id)
            if gcal_event is None:
                self._create_event(event, stats)
            else:
                self._update_event_if_changed(event, gcal_event, stats)

        # Delete events that no longer exist in source
        for unik_id, gcal_event in existing_by_unik_id.items():
            if unik_id not in source_ids:
                self._delete_event(gcal_event, stats)

        logger.info(
            "Sync complete – created: %d, updated: %d, deleted: %d, skipped: %d",
            stats["created"],
            stats["updated"],
            stats["deleted"],
            stats["skipped"],
        )
        return stats

    # ------------------------------------------------------------------
    # CRUD helpers
    # ------------------------------------------------------------------

    def _fetch_existing_events(self) -> List[dict]:
        """Fetch all Unikvacation-managed events from Google Calendar."""
        events: List[dict] = []
        page_token = None
        try:
            while True:
                response = (
                    self._service.events()
                    .list(
                        calendarId=self.config.google_calendar_id,
                        privateExtendedProperty=f"{_UNIK_SOURCE_KEY}=true",
                        pageToken=page_token,
                        maxResults=250,
                        singleEvents=True,
                    )
                    .execute()
                )
                events.extend(response.get("items", []))
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
        except HttpError as exc:
            logger.error("Failed to fetch existing calendar events: %s", exc)
        logger.debug("Fetched %d existing managed events", len(events))
        return events

    def _build_gcal_event(self, event: PropertyEvent) -> dict:
        """Build a Google Calendar event body from a :class:`PropertyEvent`."""
        em = self.config.event_mapping
        title = f"{em.source_title_prefix}{event.title}"

        body: dict = {
            "summary": title,
            "start": {"dateTime": _to_rfc3339(event.start_date), "timeZone": "UTC"},
            "end": {"dateTime": _to_rfc3339(event.end_date), "timeZone": "UTC"},
            "extendedProperties": {
                "private": {
                    _UNIK_ID_KEY: event.event_id,
                    _UNIK_SOURCE_KEY: "true",
                }
            },
            "colorId": em.default_color_id,
        }

        if em.include_description:
            parts = []
            if event.guest_name:
                parts.append(f"Guest: {event.guest_name}")
            if event.property_name:
                parts.append(f"Property: {event.property_name}")
            if event.description:
                parts.append(event.description)
            if event.source_url:
                parts.append(f"Source: {event.source_url}")
            body["description"] = "\n".join(parts)

        if em.include_location and event.location:
            body["location"] = event.location

        return body

    def _create_event(self, event: PropertyEvent, stats: dict) -> None:
        if self.config.dry_run:
            logger.info("[DRY-RUN] Would create event: %s (%s)", event.title, event.event_id)
            stats["created"] += 1
            return
        try:
            body = self._build_gcal_event(event)
            result = (
                self._service.events()
                .insert(calendarId=self.config.google_calendar_id, body=body)
                .execute()
            )
            logger.info("Created calendar event '%s' (GCal ID: %s)", event.title, result.get("id"))
            stats["created"] += 1
        except HttpError as exc:
            logger.error("Failed to create event '%s': %s", event.title, exc)

    def _update_event_if_changed(self, event: PropertyEvent, gcal_event: dict, stats: dict) -> None:
        new_body = self._build_gcal_event(event)
        if not _event_needs_update(gcal_event, new_body):
            stats["skipped"] += 1
            return

        if self.config.dry_run:
            logger.info("[DRY-RUN] Would update event: %s (%s)", event.title, event.event_id)
            stats["updated"] += 1
            return
        try:
            self._service.events().update(
                calendarId=self.config.google_calendar_id,
                eventId=gcal_event["id"],
                body={**gcal_event, **new_body},
            ).execute()
            logger.info("Updated calendar event '%s'", event.title)
            stats["updated"] += 1
        except HttpError as exc:
            logger.error("Failed to update event '%s': %s", event.title, exc)

    def _delete_event(self, gcal_event: dict, stats: dict) -> None:
        title = gcal_event.get("summary", gcal_event.get("id"))
        if self.config.dry_run:
            logger.info("[DRY-RUN] Would delete event: %s", title)
            stats["deleted"] += 1
            return
        try:
            self._service.events().delete(
                calendarId=self.config.google_calendar_id,
                eventId=gcal_event["id"],
            ).execute()
            logger.info("Deleted calendar event '%s'", title)
            stats["deleted"] += 1
        except HttpError as exc:
            logger.error("Failed to delete event '%s': %s", title, exc)


# ------------------------------------------------------------------
# Utility helpers
# ------------------------------------------------------------------

def _to_rfc3339(dt: datetime) -> str:
    """Convert a datetime to RFC-3339 format expected by the Calendar API."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _event_needs_update(existing: dict, new: dict) -> bool:
    """Return True if any relevant field differs between existing and new."""
    for field in ("summary", "description", "location"):
        if existing.get(field) != new.get(field):
            return True
    for boundary in ("start", "end"):
        if existing.get(boundary, {}).get("dateTime") != new.get(boundary, {}).get("dateTime"):
            return True
    return False
