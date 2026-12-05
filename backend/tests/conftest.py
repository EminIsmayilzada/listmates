"""Shared test setup: a test client on a fresh mongomock database with the seed data."""
import os

os.environ["APP_ENV"] = "test"  # use mongomock, never a real database

import httpx2  # noqa: E402
import mongomock  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import google_api, store, telegram, weather  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def _create_indexes(self, indexes, session=None):
    """mongomock's create_indexes (which Beanie calls) drops partialFilterExpression, so a partial
    unique index turns into a plain one. create_index keeps it, so call that for each index."""
    return [self.create_index(list(index.document["key"].items()), session=session,
                              **{k: v for k, v in index.document.items() if k != "key"})
            for index in indexes]


mongomock.collection.Collection.create_indexes = _create_indexes

TOKENS = {"a": "user-a-token", "b": "user-b-token", "admin": "admin-token"}


def _offline(request):
    raise httpx2.ConnectError("Google is not reachable in tests", request=request)


@pytest.fixture(autouse=True)
def no_real_google():
    """No test ever calls Google, Telegram or Open-Meteo: every app/google_api.py, app/telegram.py
    and app/weather.py request fails as if offline, unless a test puts in its own fake
    (tests/test_calendar_sync.py, tests/test_monitoring.py, tests/test_weather.py). Cached access
    tokens and forecasts never leak between tests.

    Not with monkeypatch: an autouse fixture that used it would make monkeypatch start before
    `client`, so tests that patch db.client would only be undone after the app shuts down."""
    real_make_client = google_api._make_client
    real_telegram_client = telegram._make_client
    real_weather_client = weather._make_client
    # A developer's real Gmail sender and Telegram bot in backend/.env must never be used by the tests either.
    real_gmail = (settings.GMAIL_SENDER_REFRESH_TOKEN, settings.GMAIL_SENDER_EMAIL)
    real_telegram = (settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID)
    google_api._make_client = lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(_offline))
    telegram._make_client = lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(_offline))
    weather._make_client = lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(_offline))
    settings.GMAIL_SENDER_REFRESH_TOKEN, settings.GMAIL_SENDER_EMAIL = "", ""
    settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID = "", ""
    google_api.clear_cache()
    weather.clear_cache()
    yield
    google_api._make_client = real_make_client
    telegram._make_client = real_telegram_client
    weather._make_client = real_weather_client
    weather.clear_cache()
    settings.GMAIL_SENDER_REFRESH_TOKEN, settings.GMAIL_SENDER_EMAIL = real_gmail
    settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID = real_telegram
    google_api.clear_cache()


@pytest.fixture
def client():
    """Starting the app (lifespan) connects to a new, empty mongomock database.

    reset() then fills it with the 3 mock users and the 9 seed lists, so every
    test starts from exactly the same data.
    """
    with TestClient(app) as test_client:
        test_client.portal.call(store.reset)
        yield test_client


def auth(who: str) -> dict:
    """auth("a") -> {"Authorization": "Bearer user-a-token"}"""
    return {"Authorization": f"Bearer {TOKENS[who]}"}
