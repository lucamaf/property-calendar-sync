"""APScheduler background task for periodic synchronisation."""

from typing import Callable, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler

from config import AppConfig
from logger import get_logger

logger = get_logger(__name__)

_JOB_ID = "property_calendar_sync"


def run_sync_job(sync_fn: Callable[[], None]) -> None:
    """Execute a single synchronisation cycle.

    Args:
        sync_fn: Zero-argument callable that performs the sync.
    """
    logger.info("Starting synchronisation job")
    try:
        sync_fn()
        logger.info("Synchronisation job completed successfully")
    except Exception as exc:
        logger.error("Synchronisation job failed: %s", exc, exc_info=True)


class SyncScheduler:
    """Wraps APScheduler to run the sync job at a configurable interval."""

    def __init__(self, config: AppConfig, sync_fn: Callable[[], None], blocking: bool = True) -> None:
        self.config = config
        self.sync_fn = sync_fn
        self._scheduler: Optional[BackgroundScheduler | BlockingScheduler] = None
        self._blocking = blocking

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Schedule and start the sync job.

        If *blocking* is True (the default) this call blocks until
        :meth:`stop` is called from a signal handler or another thread.
        """
        SchedulerClass = BlockingScheduler if self._blocking else BackgroundScheduler
        self._scheduler = SchedulerClass(
            timezone=self.config.scheduler.timezone,
            job_defaults={
                "misfire_grace_time": self.config.scheduler.misfire_grace_time,
                "coalesce": self.config.scheduler.coalesce,
            },
        )

        interval_minutes = self.config.sync_interval_minutes
        self._scheduler.add_job(
            self._wrapped_sync,
            trigger="interval",
            minutes=interval_minutes,
            id=_JOB_ID,
            replace_existing=True,
        )

        logger.info(
            "Scheduler started – sync will run every %d minute(s) [%s mode]",
            interval_minutes,
            "blocking" if self._blocking else "background",
        )

        # Run immediately on first start
        self._wrapped_sync()

        self._scheduler.start()

    def stop(self) -> None:
        """Stop the scheduler if it is running."""
        if self._scheduler and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("Scheduler stopped")

    def is_running(self) -> bool:
        return bool(self._scheduler and self._scheduler.running)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _wrapped_sync(self) -> None:
        run_sync_job(self.sync_fn)
