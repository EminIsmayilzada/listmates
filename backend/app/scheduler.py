"""The one background scheduler (daily resets, reminders, monthly reports, monitoring).

Features add jobs with  scheduler.add_job(func, "cron", hour=0, minute=5, id="...", replace_existing=True).
Times are Baku time. The scheduler does not run when APP_ENV=test.
"""
from datetime import datetime, time, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app import store
from app.config import TIMEZONE, settings  # TIMEZONE lives in config, so feature modules never import this one
from app.monitoring import run_checks
from app.reports import generate_all_reports

scheduler = AsyncIOScheduler(timezone=TIMEZONE)


async def reset_daily_tasks(now: datetime | None = None) -> None:
    """Nightly: record yesterday's missed daily tasks and set every daily task back to not done.

    "Yesterday" is the day before `now` in Baku (default: the current time). The missed events are
    dated 23:59 on that day, so the monthly report counts them in the month they belong to.
    """
    now = datetime.now(TIMEZONE) if now is None else now.astimezone(TIMEZONE)
    yesterday = now.date() - timedelta(days=1)
    await store.reset_daily_items(yesterday, datetime.combine(yesterday, time(23, 59), tzinfo=TIMEZONE))


# misfire_grace_time: still run if the event loop was busy at midnight (the default is only 1 second).
scheduler.add_job(reset_daily_tasks, "cron", hour=0, minute=0, id="reset_daily_tasks",
                  replace_existing=True, misfire_grace_time=3600)
# 09:00 on the 1st: last month's AI report for everyone who was active in it (app/reports.py).
scheduler.add_job(generate_all_reports, "cron", day=1, hour=9, minute=0, id="monthly_reports",
                  replace_existing=True, misfire_grace_time=3600)
# Every minute: the monitoring rules and Telegram alerts (app/monitoring.py). One run at a time; a
# run missed while the loop was busy is skipped, not made up later.
scheduler.add_job(run_checks, "interval", minutes=1, id="monitoring", replace_existing=True,
                  max_instances=1, coalesce=True, misfire_grace_time=30)


def start_scheduler() -> None:
    """Call inside the lifespan, where the event loop is running."""
    if settings.APP_ENV == "test" or scheduler.running:
        return
    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
