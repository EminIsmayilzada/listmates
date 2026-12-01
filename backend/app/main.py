"""ListMates API prototype (Assignment 2, Group 7).

Run with:  uvicorn app.main:app --reload
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import close_db, init_db
from app.handlers import register_exception_handlers
from app.routes import greeting, lists
from app.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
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
        "It uses in-memory mock data that resets whenever the server restarts. "
        "Click Authorize and paste user-a-token, user-b-token or admin-token."
    ),
)

register_exception_handlers(app)
app.include_router(greeting.router)
app.include_router(lists.router)
