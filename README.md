# Property Calendar Sync

Automatically synchronise property booking events from the [Unikvacation](https://pro.unikvacation.com) portal with your personal Google Calendar.

## Features

- 🔐 Secure credential handling via environment variables
- 🔄 Periodic synchronisation with configurable interval
- ✏️  Create, update, and delete Google Calendar events
- 🧪 Dry-run mode for safe testing
- 📋 Comprehensive logging with coloured output
- 💻 CLI interface (`sync`, `schedule`, `status`)
- ⏰ Background scheduler (APScheduler)
- 🔑 Event deduplication and change tracking

## Prerequisites

- Python 3.9+
- Google Chrome (for Selenium scraping)
- A Google Cloud project with the Calendar API enabled (see [SETUP.md](SETUP.md))

## Quick Start

```bash
# 1. Clone and enter the project
git clone https://github.com/lucamaf/property-calendar-sync.git
cd property-calendar-sync

# 2. Create a virtual environment and install dependencies
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 3. Configure credentials
cp .env.example .env
# Edit .env and fill in UNIK_USERNAME, UNIK_PASSWORD, GOOGLE_CLIENT_ID, etc.

# 4. (Optional) Customise application settings
cp config.example.json config.json
# Edit config.json as needed

# 5. Run a one-time sync
cd src
python main.py sync

# 6. Or start the background scheduler
python main.py schedule
```

## Configuration

### Environment Variables (`.env`)

| Variable | Description | Required |
|---|---|---|
| `UNIK_USERNAME` | Unikvacation login email | ✅ |
| `UNIK_PASSWORD` | Unikvacation login password | ✅ |
| `GOOGLE_CLIENT_ID` | Google OAuth2 client ID | ✅* |
| `GOOGLE_CLIENT_SECRET` | Google OAuth2 client secret | ✅* |
| `GOOGLE_REDIRECT_URI` | OAuth2 redirect URI | `http://localhost:8080/` |
| `GOOGLE_CALENDAR_ID` | Target calendar ID | `primary` |
| `GOOGLE_CREDENTIALS_FILE` | Path to credentials.json | Alternative to env vars |
| `SYNC_INTERVAL_MINUTES` | Sync frequency | `60` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |
| `DRY_RUN` | No-op mode | `false` |
| `TOKEN_PATH` | Path to store OAuth token | `token.json` |

*Or provide a `credentials.json` downloaded from Google Cloud Console.

### JSON Config (`config.json`)

Copy `config.example.json` to `config.json` for advanced settings:

```json
{
  "sync_interval_minutes": 60,
  "dry_run": false,
  "event_mapping": {
    "source_title_prefix": "[Unikvacation] ",
    "include_description": true,
    "include_location": true,
    "default_color_id": "2"
  }
}
```

## CLI Reference

```bash
# Show configuration status
python src/main.py status

# Run one-time sync
python src/main.py sync

# Run with dry-run (no changes written)
python src/main.py --dry-run sync

# Start scheduler (blocks; Ctrl+C to stop)
python src/main.py schedule

# Schedule with custom interval and run in background
python src/main.py schedule --interval 30 --no-block

# Override log level
python src/main.py --log-level DEBUG sync
```

## Running Tests

```bash
pip install -r requirements.txt
python -m pytest tests/ -v
```

## Project Structure

```
property-calendar-sync/
├── src/
│   ├── main.py          # CLI entry point
│   ├── scraper.py       # Selenium-based Unikvacation scraper
│   ├── calendar_sync.py # Google Calendar API integration
│   ├── scheduler.py     # APScheduler background task
│   ├── config.py        # Configuration management
│   └── logger.py        # Centralized logging
├── tests/
│   ├── conftest.py      # Pytest fixtures
│   ├── test_scraper.py  # Scraper unit tests
│   └── test_calendar_sync.py  # Calendar sync unit tests
├── requirements.txt
├── setup.py
├── .env.example
├── config.example.json
├── README.md
├── SETUP.md
└── CONTRIBUTING.md
```

## Documentation

- [SETUP.md](SETUP.md) – Google Cloud project & OAuth2 setup guide
- [CONTRIBUTING.md](CONTRIBUTING.md) – Development guidelines
