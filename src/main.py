"""CLI entry point with commands for sync, scheduling, and status checks."""

import sys

import click

from calendar_sync import GoogleCalendarSync
from config import load_config
from logger import get_logger, setup_logging
from scheduler import SyncScheduler
from scraper import UnikVacationScraper


@click.group()
@click.option("--config-file", default=None, help="Path to JSON config file.")
@click.option("--env-file", default=None, help="Path to .env file.")
@click.option(
    "--log-level",
    default=None,
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], case_sensitive=False),
    help="Override log level.",
)
@click.option("--dry-run", is_flag=True, default=False, help="Log actions without making changes.")
@click.pass_context
def cli(ctx: click.Context, config_file, env_file, log_level, dry_run):
    """Property Calendar Sync – synchronise Unikvacation bookings with Google Calendar."""
    ctx.ensure_object(dict)

    cfg = load_config(config_file=config_file, env_file=env_file)

    if log_level:
        cfg.log_level = log_level
    if dry_run:
        cfg.dry_run = True

    setup_logging(cfg.log_level)
    ctx.obj["config"] = cfg


@cli.command()
@click.pass_context
def sync(ctx: click.Context):
    """Run a one-time synchronisation of property events to Google Calendar."""
    cfg = ctx.obj["config"]
    logger = get_logger("cli.sync")

    if cfg.dry_run:
        logger.info("DRY-RUN mode enabled – no changes will be written")

    try:
        scraper = UnikVacationScraper(cfg)
        gcal = GoogleCalendarSync(cfg)
        gcal.authenticate()

        logger.info("Fetching events from Unikvacation…")
        events = scraper.get_events()
        logger.info("Found %d event(s)", len(events))

        stats = gcal.sync_events(events)
        click.echo(
            f"Sync complete – created: {stats['created']}, "
            f"updated: {stats['updated']}, "
            f"deleted: {stats['deleted']}, "
            f"skipped: {stats['skipped']}"
        )
    except Exception as exc:
        logger.error("Sync failed: %s", exc)
        sys.exit(1)


@cli.command()
@click.option(
    "--interval",
    default=None,
    type=int,
    help="Override sync interval in minutes.",
)
@click.option(
    "--no-block",
    is_flag=True,
    default=False,
    help="Run scheduler in background (returns immediately).",
)
@click.pass_context
def schedule(ctx: click.Context, interval, no_block):
    """Start the background scheduler to sync on a recurring interval."""
    cfg = ctx.obj["config"]
    logger = get_logger("cli.schedule")

    if interval:
        cfg.sync_interval_minutes = interval

    scraper = UnikVacationScraper(cfg)
    gcal = GoogleCalendarSync(cfg)

    try:
        gcal.authenticate()
    except Exception as exc:
        logger.error("Authentication failed: %s", exc)
        sys.exit(1)

    def _sync():
        events = scraper.get_events()
        gcal.sync_events(events)

    scheduler = SyncScheduler(cfg, _sync, blocking=not no_block)

    logger.info("Starting scheduler (interval: %d min)", cfg.sync_interval_minutes)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        scheduler.stop()
        logger.info("Scheduler stopped")


@cli.command()
@click.pass_context
def status(ctx: click.Context):
    """Check configuration status and connectivity."""
    cfg = ctx.obj["config"]
    logger = get_logger("cli.status")

    click.echo("=== Configuration Status ===")
    click.echo(f"  Unik username  : {'✓' if cfg.unik_username else '✗ NOT SET'}")
    click.echo(f"  Unik password  : {'✓' if cfg.unik_password else '✗ NOT SET'}")
    click.echo(f"  Google client  : {'✓' if cfg.google_client_id else '✗ NOT SET'}")
    click.echo(f"  Calendar ID    : {cfg.google_calendar_id}")
    click.echo(f"  Token path     : {cfg.token_path}")
    click.echo(f"  Sync interval  : {cfg.sync_interval_minutes} min")
    click.echo(f"  Dry-run mode   : {cfg.dry_run}")
    click.echo(f"  Log level      : {cfg.log_level}")

    missing = []
    if not cfg.unik_username:
        missing.append("UNIK_USERNAME")
    if not cfg.unik_password:
        missing.append("UNIK_PASSWORD")
    if not cfg.google_client_id:
        missing.append("GOOGLE_CLIENT_ID")
    if not cfg.google_client_secret:
        missing.append("GOOGLE_CLIENT_SECRET")

    if missing:
        click.echo(f"\n⚠  Missing configuration: {', '.join(missing)}")
        click.echo("   Copy .env.example to .env and fill in the values.")
        sys.exit(1)
    else:
        click.echo("\n✓ Configuration looks complete")


if __name__ == "__main__":
    cli()
