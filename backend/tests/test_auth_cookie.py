"""Signing requests with the login cookie (issue #1), and when mock tokens are allowed."""
from datetime import timedelta

import jwt
import pytest

from app.config import settings
from app.models import User
from app.models.base import utcnow
from app.sessions import SESSION_COOKIE, create_session_token
from conftest import auth

TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", TEST_JWT_SECRET)


def sign_in_as(client, user_id: str) -> None:
    """Put a login cookie for this user in the test client, like the browser after Google sign-in.

    The domain is the one the test client gives cookies from the server's responses, so the
    logout response can remove it the same way a browser would.
    """
    client.cookies.set(SESSION_COOKIE, create_session_token(user_id), domain="testserver.local", path="/")


def error_code(response) -> str:
    return response.json()["error"]["code"]


def add_google_user(client, user_id="user_abc123", name="Nigar Aliyeva", email="nigar@example.com"):
    async def _add():
        await User(id=user_id, name=name, email=email, googleSub="google-123",
                   googleRefreshToken="secret-refresh").insert()
    client.portal.call(_add)


# --- Cookie sign-in ----------------------------------------------------------

def test_cookie_signs_in_a_seed_user(client):
    sign_in_as(client, "user-a")
    response = client.get("/api/v1/lists")
    assert response.status_code == 200
    assert response.json()["meta"]["total"] == 6
    assert client.get("/api/v1/auth/me").json()["data"]["id"] == "user-a"


def test_cookie_signs_in_a_google_user(client):
    add_google_user(client)
    sign_in_as(client, "user_abc123")

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["name"] == "Nigar Aliyeva"
    assert "secret-refresh" not in me.text

    assert client.get("/api/v1/lists").json()["data"] == []  # a new user has no lists yet
    created = client.post("/api/v1/lists", json={"title": "First list"})
    assert created.status_code == 201
    assert created.json()["data"]["ownerId"] == "user_abc123"


def test_cookie_user_cannot_see_others_personal_lists(client):
    add_google_user(client)
    sign_in_as(client, "user_abc123")
    response = client.get("/api/v1/lists/list_103")  # user-a's Personal list
    assert response.status_code == 404


def test_garbage_cookie_is_invalid(client):
    client.cookies.set(SESSION_COOKIE, "not-a-jwt")
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


def test_cookie_signed_with_another_secret_is_invalid(client):
    forged = jwt.encode({"sub": "admin", "exp": utcnow() + timedelta(days=1)}, "someone-elses-secret",
                        algorithm="HS256")
    client.cookies.set(SESSION_COOKIE, forged)
    response = client.get("/api/v1/lists")
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


def test_expired_cookie_is_invalid(client):
    expired = jwt.encode({"sub": "user-a", "iat": utcnow() - timedelta(days=8),
                          "exp": utcnow() - timedelta(days=1)}, TEST_JWT_SECRET, algorithm="HS256")
    client.cookies.set(SESSION_COOKIE, expired)
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"
    assert "sign in again" in response.json()["error"]["message"]


def test_cookie_without_expiry_is_invalid(client):
    client.cookies.set(SESSION_COOKIE, jwt.encode({"sub": "user-a"}, TEST_JWT_SECRET, algorithm="HS256"))
    assert client.get("/api/v1/auth/me").status_code == 401


def test_cookie_for_a_deleted_user_is_invalid(client):
    sign_in_as(client, "user_does_not_exist")
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


def test_cookie_is_invalid_when_the_server_has_no_jwt_secret(client, monkeypatch):
    sign_in_as(client, "user-a")
    monkeypatch.setattr(settings, "JWT_SECRET", "")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_logout_then_requests_need_sign_in_again(client):
    sign_in_as(client, "user-a")
    assert client.get("/api/v1/auth/me").status_code == 200

    assert client.post("/api/v1/auth/logout").status_code == 200

    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert error_code(response) == "AUTH_REQUIRED"


def test_no_cookie_and_no_header_needs_sign_in(client):
    response = client.get("/api/v1/lists")
    assert response.status_code == 401
    assert error_code(response) == "AUTH_REQUIRED"


# --- Mock tokens -------------------------------------------------------------

@pytest.mark.parametrize("env", ["test", "development"])
def test_mock_tokens_work_in_test_and_development(client, monkeypatch, env):
    monkeypatch.setattr(settings, "APP_ENV", env)
    response = client.get("/api/v1/auth/me", headers=auth("b"))
    assert response.status_code == 200
    assert response.json()["data"]["id"] == "user-b"


def test_mock_tokens_are_refused_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    response = client.get("/api/v1/lists", headers=auth("admin"))
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


def test_cookie_still_works_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    sign_in_as(client, "user-a")
    assert client.get("/api/v1/auth/me").json()["data"]["id"] == "user-a"


def test_mock_token_wins_over_the_cookie_in_development(client):
    """In Swagger you can act as user-b even while the browser is signed in as someone else."""
    sign_in_as(client, "user-a")
    response = client.get("/api/v1/auth/me", headers=auth("b"))
    assert response.json()["data"]["id"] == "user-b"


def test_wrong_mock_token_is_refused_even_with_a_good_cookie(client):
    sign_in_as(client, "user-a")
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"
