"""GET /health: 200 when MongoDB answers the ping, 503 when it does not."""
import asyncio

import pytest

from app import db
from app.main import app
from tests.conftest import auth


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "ListMates API is healthy.",
        "data": {"status": "ok", "db": "ok", "version": app.version},
    }


def test_health_needs_no_auth(client):
    # No header at all works, and a bad token is ignored (the endpoint never reads it).
    assert client.get("/health").status_code == 200
    assert client.get("/health", headers={"Authorization": "Bearer wrong"}).status_code == 200
    assert client.get("/health", headers=auth("a")).status_code == 200


def test_health_db_down(client, monkeypatch):
    async def broken_ping():
        raise ConnectionError("no route to host")

    monkeypatch.setattr(db, "ping_db", broken_ping)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "error": {"code": "SERVICE_UNAVAILABLE", "message": "The database is not reachable.",
                  "details": [{"field": "db", "message": "down"}]},
    }


def test_health_db_timeout(client, monkeypatch):
    """A ping that never answers is cut off after PING_TIMEOUT_SECONDS and reported as down."""
    class SilentAdmin:
        async def command(self, name):
            await asyncio.sleep(5)

    class SilentClient:
        admin = SilentAdmin()

    monkeypatch.setattr(db, "PING_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(db, "client", SilentClient())  # undone before the app shuts down
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_ping_uses_the_connected_client(client, monkeypatch):
    """ping_db() pings the client init_db() stored in db.client, and does not make a new one."""
    calls = []

    class RecordingAdmin:
        async def command(self, name):
            calls.append(name)
            return {"ok": 1}

    class RecordingClient:
        admin = RecordingAdmin()

    def no_new_client():
        raise AssertionError("ping_db() made a new client")

    monkeypatch.setattr(db, "client", RecordingClient())
    monkeypatch.setattr(db, "_make_client", no_new_client)
    assert client.get("/health").status_code == 200
    assert calls == ["ping"]


def test_ping_timeout_is_long_enough_for_a_remote_cluster():
    assert db.PING_TIMEOUT_SECONDS >= 5


def test_ping_before_init_db_raises(monkeypatch):
    monkeypatch.setattr(db, "client", None)
    with pytest.raises(RuntimeError):
        asyncio.run(db.ping_db())


def test_health_not_under_api_prefix(client):
    assert client.get("/api/v1/health").status_code == 404
