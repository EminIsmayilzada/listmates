"""The one background scheduler (daily resets, reminders, monthly reports).

Features add jobs with  scheduler.add_job(func, "cron", hour=0, minute=5, id="...", replace_existing=True).
Times are Baku time. The scheduler does not run when APP_ENV=test.
"""
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings

TIMEZONE = ZoneInfo("Asia/Baku")

scheduler = AsyncIOScheduler(timezone=TIMEZONE)


def start_scheduler() -> None:
    """Call inside the lifespan, where the event loop is running."""
    if settings.APP_ENV == "test" or scheduler.running:
        return
    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
