"""Shared test setup: a test client on a fresh mongomock database with the seed data."""
import os

os.environ["APP_ENV"] = "test"  # use mongomock, never a real database

import mongomock  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import store  # noqa: E402
from app.main import app  # noqa: E402


def _create_indexes(self, indexes, session=None):
    """mongomock's create_indexes (which Beanie calls) drops partialFilterExpression, so a partial
    unique index turns into a plain one. create_index keeps it, so call that for each index."""
    return [self.create_index(list(index.document["key"].items()), session=session,
                              **{k: v for k, v in index.document.items() if k != "key"})
            for index in indexes]


mongomock.collection.Collection.create_indexes = _create_indexes

TOKENS = {"a": "user-a-token", "b": "user-b-token", "admin": "admin-token"}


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
