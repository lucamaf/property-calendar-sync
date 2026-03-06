# Contributing

Thank you for your interest in contributing to Property Calendar Sync!

---

## Development Setup

```bash
git clone https://github.com/lucamaf/property-calendar-sync.git
cd property-calendar-sync
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy the example config files:

```bash
cp .env.example .env
cp config.example.json config.json
```

---

## Running Tests

```bash
python -m pytest tests/ -v
```

All tests should pass before submitting a pull request.

---

## Code Style

- Follow [PEP 8](https://peps.python.org/pep-0008/) for formatting.
- Use type hints where practical.
- Write docstrings for public classes, methods, and functions.
- Keep functions focused and small.

---

## Project Structure

| Path | Purpose |
|---|---|
| `src/main.py` | CLI entry point (Click commands) |
| `src/scraper.py` | Selenium scraper for Unikvacation |
| `src/calendar_sync.py` | Google Calendar API integration |
| `src/scheduler.py` | APScheduler background task |
| `src/config.py` | Configuration loading and validation |
| `src/logger.py` | Centralized logging setup |
| `tests/` | Pytest unit tests |

---

## Submitting Changes

1. Fork the repository and create a branch: `git checkout -b feature/my-feature`.
2. Make your changes and add/update tests.
3. Run the test suite: `python -m pytest tests/ -v`.
4. Commit and push your branch.
5. Open a pull request against `main`.

---

## Reporting Issues

Please open a GitHub issue with:

- A clear description of the problem.
- Steps to reproduce.
- Expected vs. actual behaviour.
- Python version and OS.
