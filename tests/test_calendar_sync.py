"""Unit tests for the Google Calendar sync module."""

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

SRC_DIR = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from calendar_sync import (
    GoogleCalendarSync,
    _event_needs_update,
    _to_rfc3339,
    _UNIK_ID_KEY,
    _UNIK_SOURCE_KEY,
)
from scraper import PropertyEvent


class TestToRfc3339:
    """Tests for the _to_rfc3339 utility."""

    def test_naive_datetime_gets_utc(self):
        dt = datetime(2024, 6, 1, 14, 0, 0)
        result = _to_rfc3339(dt)
        assert "2024-06-01" in result
        assert "+00:00" in result or "Z" in result or "UTC" in result

    def test_aware_datetime_preserved(self):
        dt = datetime(2024, 6, 1, 14, 0, 0, tzinfo=timezone.utc)
        result = _to_rfc3339(dt)
        assert "2024-06-01" in result


class TestEventNeedsUpdate:
    """Tests for the _event_needs_update helper."""

    def _base_event(self):
        return {
            "summary": "Test Event",
            "description": "Some description",
            "location": "Test Location",
            "start": {"dateTime": "2024-06-01T14:00:00+00:00"},
            "end": {"dateTime": "2024-06-08T11:00:00+00:00"},
        }

    def test_identical_events_no_update_needed(self):
        event = self._base_event()
        assert not _event_needs_update(event, dict(event))

    def test_summary_change_triggers_update(self):
        existing = self._base_event()
        new = dict(existing)
        new["summary"] = "Changed Summary"
        assert _event_needs_update(existing, new)

    def test_description_change_triggers_update(self):
        existing = self._base_event()
        new = dict(existing)
        new["description"] = "New description"
        assert _event_needs_update(existing, new)

    def test_location_change_triggers_update(self):
        existing = self._base_event()
        new = dict(existing)
        new["location"] = "New Location"
        assert _event_needs_update(existing, new)

    def test_start_date_change_triggers_update(self):
        existing = self._base_event()
        new = dict(existing)
        new["start"] = {"dateTime": "2024-06-02T14:00:00+00:00"}
        assert _event_needs_update(existing, new)

    def test_end_date_change_triggers_update(self):
        existing = self._base_event()
        new = dict(existing)
        new["end"] = {"dateTime": "2024-06-09T11:00:00+00:00"}
        assert _event_needs_update(existing, new)


class TestGoogleCalendarSyncAuthentication:
    """Tests for the authentication flow."""

    def test_authenticate_loads_valid_token(self, app_config, tmp_path):
        token_file = tmp_path / "token.json"
        app_config.token_path = str(token_file)

        mock_creds = MagicMock()
        mock_creds.valid = True

        gcal = GoogleCalendarSync(app_config)

        with (
            patch("calendar_sync.Credentials.from_authorized_user_file", return_value=mock_creds),
            patch("calendar_sync.build") as mock_build,
        ):
            token_file.touch()  # Make file exist
            gcal.authenticate()
            mock_build.assert_called_once_with("calendar", "v3", credentials=mock_creds)

    def test_authenticate_refreshes_expired_token(self, app_config, tmp_path):
        token_file = tmp_path / "token.json"
        app_config.token_path = str(token_file)

        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "some-refresh-token"
        mock_creds.to_json.return_value = "{}"

        gcal = GoogleCalendarSync(app_config)

        with (
            patch("calendar_sync.Credentials.from_authorized_user_file", return_value=mock_creds),
            patch("calendar_sync.Request") as mock_request,
            patch("calendar_sync.build"),
        ):
            token_file.touch()
            gcal.authenticate()
            mock_creds.refresh.assert_called_once()

    def test_authenticate_runs_oauth_flow_when_no_token(self, app_config, tmp_path):
        app_config.token_path = str(tmp_path / "nonexistent_token.json")
        app_config.google_credentials_file = str(tmp_path / "nonexistent_creds.json")

        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_creds.to_json.return_value = "{}"
        mock_flow = MagicMock()
        mock_flow.run_local_server.return_value = mock_creds

        gcal = GoogleCalendarSync(app_config)

        with (
            patch("calendar_sync.InstalledAppFlow.from_client_config", return_value=mock_flow),
            patch("calendar_sync.build"),
        ):
            gcal.authenticate()
            mock_flow.run_local_server.assert_called_once()

    def test_build_client_config_raises_without_credentials(self, app_config, tmp_path):
        app_config.google_client_id = ""
        app_config.google_client_secret = ""
        app_config.google_credentials_file = str(tmp_path / "no_creds.json")

        gcal = GoogleCalendarSync(app_config)
        with pytest.raises(ValueError, match="Google OAuth credentials not found"):
            gcal._build_client_config()

    def test_build_client_config_uses_env_vars(self, app_config, tmp_path):
        app_config.google_client_id = "my-client-id"
        app_config.google_client_secret = "my-secret"
        app_config.google_credentials_file = str(tmp_path / "no_creds.json")

        gcal = GoogleCalendarSync(app_config)
        config = gcal._build_client_config()
        assert config["installed"]["client_id"] == "my-client-id"
        assert config["installed"]["client_secret"] == "my-secret"


class TestGoogleCalendarSyncEvents:
    """Tests for event CRUD operations."""

    def _make_gcal(self, app_config, mock_gcal_service):
        gcal = GoogleCalendarSync(app_config)
        gcal._service = mock_gcal_service
        return gcal

    def test_sync_creates_new_event(self, app_config, sample_event, mock_gcal_service):
        gcal = self._make_gcal(app_config, mock_gcal_service)
        app_config.dry_run = False

        stats = gcal.sync_events([sample_event])
        assert stats["created"] == 1
        mock_gcal_service.events.return_value.insert.return_value.execute.assert_called()

    def test_sync_dry_run_does_not_call_api(self, app_config, sample_event, mock_gcal_service):
        gcal = self._make_gcal(app_config, mock_gcal_service)
        app_config.dry_run = True

        stats = gcal.sync_events([sample_event])
        assert stats["created"] == 1
        mock_gcal_service.events.return_value.insert.return_value.execute.assert_not_called()

    def test_sync_deletes_removed_events(self, app_config, sample_event, mock_gcal_service):
        # Simulate an existing managed event that is no longer in the source
        existing_gcal_event = {
            "id": "gcal-old-event",
            "summary": "[Test] Old Event",
            "extendedProperties": {
                "private": {
                    _UNIK_ID_KEY: "old-event-id",
                    _UNIK_SOURCE_KEY: "true",
                }
            },
        }
        mock_gcal_service.events.return_value.list.return_value.execute.return_value = {
            "items": [existing_gcal_event],
            "nextPageToken": None,
        }
        gcal = self._make_gcal(app_config, mock_gcal_service)
        app_config.dry_run = False

        # Source only has sample_event (different ID), so old event should be deleted
        stats = gcal.sync_events([sample_event])
        assert stats["deleted"] == 1
        assert stats["created"] == 1

    def test_sync_updates_changed_event(self, app_config, sample_event, mock_gcal_service):
        existing_gcal_event = {
            "id": "gcal-existing",
            "summary": "[Test] Old Title",
            "description": "Old description",
            "location": "",
            "start": {"dateTime": "2024-06-01T14:00:00+00:00"},
            "end": {"dateTime": "2024-06-08T11:00:00+00:00"},
            "extendedProperties": {
                "private": {
                    _UNIK_ID_KEY: sample_event.event_id,
                    _UNIK_SOURCE_KEY: "true",
                }
            },
        }
        mock_gcal_service.events.return_value.list.return_value.execute.return_value = {
            "items": [existing_gcal_event],
            "nextPageToken": None,
        }
        gcal = self._make_gcal(app_config, mock_gcal_service)
        app_config.dry_run = False

        # sample_event has different title prefix, so update should be triggered
        stats = gcal.sync_events([sample_event])
        assert stats["updated"] == 1

    def test_sync_skips_unchanged_event(self, app_config, sample_event, mock_gcal_service):
        # Build the exact body that would be generated so it matches
        gcal = self._make_gcal(app_config, mock_gcal_service)
        expected_body = gcal._build_gcal_event(sample_event)

        existing_gcal_event = {
            "id": "gcal-existing",
            "extendedProperties": {
                "private": {
                    _UNIK_ID_KEY: sample_event.event_id,
                    _UNIK_SOURCE_KEY: "true",
                }
            },
            **expected_body,
        }
        mock_gcal_service.events.return_value.list.return_value.execute.return_value = {
            "items": [existing_gcal_event],
            "nextPageToken": None,
        }

        stats = gcal.sync_events([sample_event])
        assert stats["skipped"] == 1
        assert stats["updated"] == 0

    def test_build_gcal_event_structure(self, app_config, sample_event):
        gcal = GoogleCalendarSync(app_config)
        body = gcal._build_gcal_event(sample_event)

        assert "[Test] " in body["summary"]
        assert "Beach House Booking" in body["summary"]
        assert body["extendedProperties"]["private"][_UNIK_ID_KEY] == sample_event.event_id
        assert body["extendedProperties"]["private"][_UNIK_SOURCE_KEY] == "true"
        assert "start" in body
        assert "end" in body

    def test_build_gcal_event_includes_description(self, app_config, sample_event):
        app_config.event_mapping.include_description = True
        gcal = GoogleCalendarSync(app_config)
        body = gcal._build_gcal_event(sample_event)
        assert "John Doe" in body.get("description", "")

    def test_build_gcal_event_excludes_description(self, app_config, sample_event):
        app_config.event_mapping.include_description = False
        gcal = GoogleCalendarSync(app_config)
        body = gcal._build_gcal_event(sample_event)
        assert "description" not in body

    def test_build_gcal_event_includes_location(self, app_config, sample_event):
        app_config.event_mapping.include_location = True
        gcal = GoogleCalendarSync(app_config)
        body = gcal._build_gcal_event(sample_event)
        assert body.get("location") == sample_event.location

    def test_build_gcal_event_excludes_location(self, app_config, sample_event):
        app_config.event_mapping.include_location = False
        gcal = GoogleCalendarSync(app_config)
        body = gcal._build_gcal_event(sample_event)
        assert "location" not in body

    def test_sync_requires_authentication(self, app_config, sample_event):
        gcal = GoogleCalendarSync(app_config)
        # _service is None by default
        with pytest.raises(RuntimeError, match="authenticate()"):
            gcal.sync_events([sample_event])

    def test_sync_empty_source_deletes_all_existing(self, app_config, mock_gcal_service):
        existing_gcal_event = {
            "id": "gcal-to-delete",
            "summary": "[Test] Gone",
            "extendedProperties": {
                "private": {
                    _UNIK_ID_KEY: "gone-evt",
                    _UNIK_SOURCE_KEY: "true",
                }
            },
        }
        mock_gcal_service.events.return_value.list.return_value.execute.return_value = {
            "items": [existing_gcal_event],
            "nextPageToken": None,
        }
        gcal = self._make_gcal(app_config, mock_gcal_service)
        app_config.dry_run = False

        stats = gcal.sync_events([])
        assert stats["deleted"] == 1
        assert stats["created"] == 0
