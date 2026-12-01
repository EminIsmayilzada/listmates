"""Shared test setup: a test client and fresh mock data before every test."""
import os

os.environ["APP_ENV"] = "test"  # use mongomock, never a real database

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import store  # noqa: E402
from app.main import app  # noqa: E402

TOKENS = {"a": "user-a-token", "b": "user-b-token", "admin": "admin-token"}


@pytest.fixture(autouse=True)
def fresh_data():
    store.reset()


@pytest.fixture
def client():
    return TestClient(app)


def auth(who: str) -> dict:
    """auth("a") -> {"Authorization": "Bearer user-a-token"}"""
    return {"Authorization": f"Bearer {TOKENS[who]}"}
