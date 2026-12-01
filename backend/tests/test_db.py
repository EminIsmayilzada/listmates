"""The app starts up against mongomock when APP_ENV=test."""
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app import db
from app.config import settings
from app.main import app


def test_settings_use_test_env():
    assert settings.APP_ENV == "test"


def test_lifespan_connects_to_mongomock():
    with TestClient(app):
        assert isinstance(db.client, AsyncMongoMockClient)
    assert db.client is None
