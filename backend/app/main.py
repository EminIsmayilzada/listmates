"""ListMates API prototype (Assignment 2, Group 7).

Run with:  uvicorn app.main:app --reload
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import metrics, store
from app.config import settings
from app.db import close_db, init_db
from app.handlers import register_exception_handlers
from app.routes import (ai, auth, feed, files, games, greeting, groups, health, lists, notifications, reports,
                        social, tasks, users, weather)
from app.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if settings.APP_ENV != "production":
        await store.seed_if_empty()  # mock users and seed lists for development
    start_scheduler()  # does nothing when APP_ENV=test
    yield
    stop_scheduler()
    close_db()


app = FastAPI(
    lifespan=lifespan,
    title="ListMates API",
    version="1.0.0",
    description=(
        "Prototype REST API for ListMates, a social notes and to-do website. "
        "It stores data in MongoDB and loads mock data into an empty development database. "
        "Click Authorize and paste user-a-token, user-b-token or admin-token."
    ),
)

register_exception_handlers(app)
# Status code and duration of every request, for the monitoring alerts (app/monitoring.py).
app.add_middleware(metrics.RequestMetricsMiddleware)
app.include_router(health.router)
app.include_router(greeting.router)
app.include_router(auth.router)
app.include_router(lists.router)
app.include_router(ai.router)
app.include_router(reports.router)
app.include_router(games.router)
app.include_router(tasks.router)
app.include_router(notifications.router)
app.include_router(users.router)
app.include_router(feed.router)
app.include_router(social.router)
app.include_router(files.router)
app.include_router(groups.router)
app.include_router(weather.router)
