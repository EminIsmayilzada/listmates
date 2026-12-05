"""Production settings (issue #28): Secure cookies, no seed data, no mock tokens, a strict APP_ENV,
and the files the k3s deployment reads (backend/.env.production.example, k8s/app/backend.yaml)."""
import asyncio
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
from pydantic import ValidationError

from app import db, google_oauth, main, seed
from app.config import Settings, settings
from app.models import TodoList, User
from app.routes.auth import STATE_COOKIE
from app.sessions import SESSION_COOKIE
from conftest import auth

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
LOGIN = "/api/v1/auth/google/login"
CALLBACK = "/api/v1/auth/google/callback"


@pytest.fixture
def google_settings(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "https://testserver" + CALLBACK)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-that-is-long-enough-for-hs256")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://frontend.test")

    async def exchange_code(code):
        return {"access_token": "fake-access", "refresh_token": "fake-refresh", "expires_in": 3599}

    async def fetch_profile(access_token):
        return {"sub": "google-prod", "email": "prod@example.com", "email_verified": True, "name": "Prod User"}

    monkeypatch.setattr(google_oauth, "exchange_code", exchange_code)
    monkeypatch.setattr(google_oauth, "fetch_profile", fetch_profile)


def set_cookie(response, name: str) -> str:
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{name}="):
            return header.lower()
    raise AssertionError(f"no Set-Cookie for {name}")


def is_secure(cookie_header: str) -> bool:
    return "secure" in [part.strip() for part in cookie_header.split(";")]


# --- Secure cookies -------------------------------------------------------------------------------

def test_cookies_are_not_secure_in_development(client, google_settings, monkeypatch):
    """http://localhost would never send a Secure cookie back, so development must not set it."""
    monkeypatch.setattr(settings, "APP_ENV", "development")
    response = client.get(LOGIN, follow_redirects=False)
    assert not is_secure(set_cookie(response, STATE_COOKIE))
    assert not is_secure(set_cookie(client.post("/api/v1/auth/logout"), SESSION_COOKIE))


def test_whole_sign_in_uses_secure_cookies_in_production(client, google_settings, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    # Over HTTPS, as behind the Ingress: the client only sends Secure cookies back over https.
    https = TestClient(main.app, base_url="https://testserver")  # the app is already started by `client`

    login = https.get(LOGIN, follow_redirects=False)
    state_cookie = set_cookie(login, STATE_COOKIE)
    assert is_secure(state_cookie) and "httponly" in state_cookie and "samesite=lax" in state_cookie
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]

    callback = https.get(CALLBACK, params={"code": "one-time-code", "state": state}, follow_redirects=False)
    assert callback.headers["location"] == "https://frontend.test/"
    session_cookie = set_cookie(callback, SESSION_COOKIE)
    assert is_secure(session_cookie) and "httponly" in session_cookie and "samesite=lax" in session_cookie
    assert is_secure(set_cookie(callback, STATE_COOKIE))  # the one-time state cookie is removed

    assert https.get("/api/v1/auth/me").json()["data"]["email"] == "prod@example.com"
    assert is_secure(set_cookie(https.post("/api/v1/auth/logout"), SESSION_COOKIE))


def test_failed_sign_in_removes_the_state_cookie_securely_in_production(client, google_settings, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    response = client.get(CALLBACK, params={"code": "x", "state": "wrong"}, follow_redirects=False)
    assert response.headers["location"] == "https://frontend.test/login?error=invalid_state"
    assert is_secure(set_cookie(response, STATE_COOKIE))


# --- Mock tokens ----------------------------------------------------------------------------------

def test_mock_tokens_are_off_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    for who in ("a", "b", "admin"):
        response = client.get("/api/v1/auth/me", headers=auth(who))
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_TOKEN"


# --- No seed data in production -------------------------------------------------------------------

def start_app(monkeypatch, app_env: str) -> tuple[int, int]:
    """Start the app (its lifespan) on a new, empty mongomock database with APP_ENV=app_env and
    return (users, lists) right after startup. The scheduler stays off."""
    monkeypatch.setattr(settings, "APP_ENV", app_env)
    monkeypatch.setattr(db, "_make_client", lambda: AsyncMongoMockClient(tz_aware=True))
    monkeypatch.setattr(main, "start_scheduler", lambda: None)

    async def count():
        return await User.count(), await TodoList.count()

    with TestClient(main.app) as started:
        return started.portal.call(count)


def test_production_start_does_not_seed(monkeypatch):
    assert start_app(monkeypatch, "production") == (0, 0)


def test_development_start_seeds_an_empty_database(monkeypatch):
    assert start_app(monkeypatch, "development") == (3, 9)


def test_seed_script_refuses_production(monkeypatch):
    """`python -m app.seed` drops every collection, and the production database is called listmates."""
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "MONGODB_DB", "listmates")
    with pytest.raises(seed.SeedRefused, match="production"):
        asyncio.run(seed.main())
    with pytest.raises(seed.SeedRefused, match="production"):
        asyncio.run(seed.main(copy_activity_to="someone@example.com"))
    assert db.client is None  # it never connected


# --- APP_ENV --------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["development", "test", "production"])
def test_app_env_accepts_the_three_values(value):
    assert Settings(_env_file=None, APP_ENV=value).APP_ENV == value


@pytest.mark.parametrize("value", ["prod", "Production", "staging", ""])
def test_app_env_refuses_anything_else(value):
    """A typo must stop the app, not quietly run production as a development server."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV=value)


# --- The deployment files -------------------------------------------------------------------------

def env_lines(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key] = value
    return values


def test_production_example_is_valid_for_kubectl():
    """kubectl --from-env-file keeps everything after "=", so no comments or quotes after a value."""
    for line in (BACKEND / ".env.production.example").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        assert re.fullmatch(r"[A-Z_][A-Z0-9_]*=[^\s#\"']*", line), line


def test_production_example_has_every_setting_and_no_secrets():
    production = env_lines(BACKEND / ".env.production.example")
    development = env_lines(BACKEND / ".env.example")
    set_by_the_deployment = {"MONGODB_DB", "FRONTEND_URL", "GOOGLE_REDIRECT_URI"}
    assert set(production) == set(development) - set_by_the_deployment
    assert set(production) <= set(Settings.model_fields)
    assert production["APP_ENV"] == "production"
    for key in ("MONGODB_URI", "GOOGLE_CLIENT_SECRET", "JWT_SECRET", "GROQ_API_KEY", "GEMINI_API_KEY",
                "GMAIL_SENDER_REFRESH_TOKEN", "TELEGRAM_BOT_TOKEN"):
        assert production[key] == "", key


def test_backend_deployment_sets_production_itself():
    """APP_ENV=production is in the Deployment, not only in the Secret, and there is one replica."""
    manifest = (REPO / "k8s" / "app" / "backend.yaml").read_text(encoding="utf-8")
    assert re.search(r'- name: APP_ENV\n\s+value: "production"', manifest)
    assert re.search(r'- name: MONGODB_DB\n\s+value: "listmates"', manifest)
    assert re.search(r"^  replicas: 1$", manifest, re.MULTILINE)
    assert "name: listmates-backend" in manifest  # envFrom: the Secret deploy.sh makes
    assert manifest.count("path: /health") == 2  # readiness and liveness
