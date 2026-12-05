"""Google sign-in (issue #1). Google is always faked: no internet, no real keys."""
import asyncio
from urllib.parse import parse_qs, urlparse

import httpx2
import jwt
import pytest

from app import google_oauth
from app.config import settings
from app.models import User
from app.sessions import SESSION_COOKIE, SESSION_MAX_AGE
from conftest import auth

LOGIN = "/api/v1/auth/google/login"
CALLBACK = "/api/v1/auth/google/callback"
FRONTEND = "http://frontend.test"
TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

PROFILE = {"sub": "google-123", "email": "nigar@example.com", "email_verified": True,
           "name": "Nigar Aliyeva", "picture": "https://example.com/nigar.png"}


@pytest.fixture(autouse=True)
def google_settings(monkeypatch):
    """Fake Google settings, so the tests never depend on anyone's backend/.env."""
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "http://testserver" + CALLBACK)
    monkeypatch.setattr(settings, "JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "FRONTEND_URL", FRONTEND)


class FakeGoogle:
    """Stands in for exchange_code and fetch_profile and remembers what it was asked."""

    def __init__(self, monkeypatch):
        self.tokens = {"access_token": "fake-access", "refresh_token": "fake-refresh", "expires_in": 3599}
        self.profile = dict(PROFILE)
        self.fail = False
        self.codes: list[str] = []
        monkeypatch.setattr(google_oauth, "exchange_code", self.exchange_code)
        monkeypatch.setattr(google_oauth, "fetch_profile", self.fetch_profile)

    async def exchange_code(self, code):
        self.codes.append(code)
        if self.fail:
            raise google_oauth.GoogleAuthError("Google refused the code (400, invalid_grant)")
        return self.tokens

    async def fetch_profile(self, access_token):
        assert access_token == self.tokens["access_token"]
        return self.profile


@pytest.fixture
def google(monkeypatch):
    return FakeGoogle(monkeypatch)


def start_login(client) -> str:
    """Open the login endpoint like a browser and return the state sent to Google."""
    response = client.get(LOGIN, follow_redirects=False)
    assert response.status_code == 302
    return parse_qs(urlparse(response.headers["location"]).query)["state"][0]


def finish_login(client, state: str, code: str = "one-time-code"):
    return client.get(CALLBACK, params={"code": code, "state": state}, follow_redirects=False)


def cookie_header(response, name: str) -> str:
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{name}="):
            return header
    raise AssertionError(f"no Set-Cookie for {name}")


def find_user(client, **query):
    async def _find():
        return await User.find_one(query)
    return client.portal.call(_find)


# --- /auth/google/login ------------------------------------------------------

def test_login_redirects_to_google_with_the_right_parameters(client):
    response = client.get(LOGIN, follow_redirects=False)
    assert response.status_code == 302
    url = urlparse(response.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == google_oauth.AUTHORIZE_URL
    params = {key: values[0] for key, values in parse_qs(url.query).items()}
    assert params["client_id"] == "test-client-id.apps.googleusercontent.com"
    assert params["redirect_uri"] == "http://testserver" + CALLBACK
    assert params["response_type"] == "code"
    # Only basic scopes, so Google shows no "hasn't verified this app" page. Calendar has its own
    # connect flow (tests/test_calendar_connect.py); Gmail is never asked for.
    assert params["scope"].split() == ["openid", "email", "profile"]
    assert "calendar" not in params["scope"] and "gmail" not in params["scope"]
    assert "access_type" not in params  # no refresh token at sign-in
    assert params["prompt"] == "select_account"
    assert params["include_granted_scopes"] == "true"
    assert len(params["state"]) >= 32

    state_cookie = cookie_header(response, "listmates_oauth_state")
    assert "httponly" in state_cookie.lower() and "samesite=lax" in state_cookie.lower()
    signed = state_cookie.split(";")[0].split("=", 1)[1]
    flow = jwt.decode(signed, TEST_JWT_SECRET, algorithms=["HS256"])
    assert flow["state"] == params["state"] and flow["flow"] == "login"
    assert flow["exp"] - flow["iat"] == 10 * 60


def test_login_gives_a_new_state_every_time(client):
    assert start_login(client) != start_login(client)


def test_login_without_google_settings_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    response = client.get(LOGIN, follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_NOT_CONFIGURED"


# --- /auth/google/callback ---------------------------------------------------

def test_first_sign_in_creates_the_user_and_sets_the_login_cookie(client, google):
    response = finish_login(client, start_login(client))

    assert response.status_code == 302
    assert response.headers["location"] == FRONTEND + "/"
    assert google.codes == ["one-time-code"]

    user = find_user(client, googleSub="google-123")
    assert user.id.startswith("user_")
    assert (user.name, user.email, user.avatarUrl) == ("Nigar Aliyeva", "nigar@example.com",
                                                        "https://example.com/nigar.png")
    assert user.googleRefreshToken is None  # Calendar is connected separately
    assert user.googleReconnectNeeded is False

    session = cookie_header(response, SESSION_COOKIE)
    lowered = session.lower()
    assert "httponly" in lowered and "samesite=lax" in lowered and "path=/" in lowered
    assert f"max-age={SESSION_MAX_AGE}" in lowered
    token = session.split(";")[0].split("=", 1)[1]
    payload = jwt.decode(token, TEST_JWT_SECRET, algorithms=["HS256"])
    assert payload["sub"] == user.id
    assert payload["exp"] - payload["iat"] == 7 * 24 * 60 * 60

    # the one-time state cookie is removed
    assert 'listmates_oauth_state=""' in cookie_header(response, "listmates_oauth_state")


def test_signing_in_again_updates_the_same_user(client, google):
    finish_login(client, start_login(client))
    first = find_user(client, googleSub="google-123")

    async def mark_reconnect():
        first.googleReconnectNeeded = True
        await first.save()
    client.portal.call(mark_reconnect)

    google.profile.update(name="Nigar A.", picture="https://example.com/new.png")
    finish_login(client, start_login(client))

    async def count():
        return await User.find({"googleSub": "google-123"}).count()
    assert client.portal.call(count) == 1
    user = find_user(client, googleSub="google-123")
    assert user.id == first.id
    assert (user.name, user.avatarUrl) == ("Nigar A.", "https://example.com/new.png")
    # Signing in doesn't reconnect Calendar: the banner stays until they connect it in Settings.
    assert user.googleReconnectNeeded is True


def test_sign_in_keeps_an_existing_refresh_token(client, google):
    """Users who gave Calendar before (or connected it in Settings) keep it, whatever Google sends."""
    finish_login(client, start_login(client))

    async def give_calendar():
        await User.get_motor_collection().update_one({"googleSub": "google-123"},
                                                     {"$set": {"googleRefreshToken": "calendar-refresh"}})
    client.portal.call(give_calendar)

    google.tokens["refresh_token"] = "sign-in-refresh"  # even if Google sent one, it is not stored
    finish_login(client, start_login(client))
    assert find_user(client, googleSub="google-123").googleRefreshToken == "calendar-refresh"
    del google.tokens["refresh_token"]
    finish_login(client, start_login(client))
    assert find_user(client, googleSub="google-123").googleRefreshToken == "calendar-refresh"
    assert client.get("/api/v1/auth/me").json()["data"]["calendarConnected"] is True


def test_changed_state_cookie_is_refused(client, google):
    state = start_login(client)
    client.cookies.set("listmates_oauth_state", "not-a-signed-cookie", domain="testserver.local",
                       path="/api/v1/auth/google")
    response = finish_login(client, state)
    assert response.headers["location"] == FRONTEND + "/login?error=invalid_state"
    assert google.codes == []


def test_links_an_existing_account_with_the_same_email(client, google):
    google.profile.update(sub="google-aysel", email="user-a@listmates.test", name="Aysel M.")
    finish_login(client, start_login(client))
    user = find_user(client, email="user-a@listmates.test")
    assert user.id == "user-a"
    assert user.googleSub == "google-aysel"


def test_wrong_state_is_refused_before_calling_google(client, google):
    start_login(client)
    response = finish_login(client, "not-the-state-we-sent")
    assert response.status_code == 302
    assert response.headers["location"] == FRONTEND + "/login?error=invalid_state"
    assert google.codes == []
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")


def test_callback_without_the_state_cookie_is_refused(client, google):
    response = finish_login(client, "some-state")  # never visited /login, so no state cookie
    assert response.headers["location"] == FRONTEND + "/login?error=invalid_state"
    assert google.codes == []


def test_callback_without_a_code_is_refused(client, google):
    state = start_login(client)
    response = client.get(CALLBACK, params={"state": state}, follow_redirects=False)
    assert response.headers["location"] == FRONTEND + "/login?error=invalid_state"


def test_cancel_on_googles_screen(client, google):
    state = start_login(client)
    response = client.get(CALLBACK, params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert response.headers["location"] == FRONTEND + "/login?error=access_denied"
    assert google.codes == []


def test_google_refusing_the_code(client, google):
    google.fail = True
    response = finish_login(client, start_login(client))
    assert response.headers["location"] == FRONTEND + "/login?error=google_failed"
    assert find_user(client, googleSub="google-123") is None


def test_unverified_email_is_refused(client, google):
    google.profile["email_verified"] = False
    response = finish_login(client, start_login(client))
    assert response.headers["location"] == FRONTEND + "/login?error=email_not_verified"
    assert find_user(client, googleSub="google-123") is None


def test_after_google_sign_in_the_cookie_signs_requests(client, google):
    finish_login(client, start_login(client))  # the test client keeps the cookie, like a browser
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "nigar@example.com"
    assert client.get("/api/v1/lists").status_code == 200


# --- /auth/me and /auth/logout -----------------------------------------------

def test_me_returns_the_account_without_secrets(client):
    response = client.get("/api/v1/auth/me", headers=auth("a"))
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["id"] == "user-a"
    assert data["email"] == "user-a@listmates.test"
    assert data["googleReconnectNeeded"] is False
    assert "googleRefreshToken" not in data and "googleSub" not in data


def test_me_never_shows_the_refresh_token(client, google):
    google.profile.update(sub="google-aysel", email="user-a@listmates.test")
    finish_login(client, start_login(client))
    response = client.get("/api/v1/auth/me", headers=auth("a"))
    assert "fake-refresh" not in response.text
    assert "google-aysel" not in response.text


def test_me_needs_sign_in(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_logout_removes_the_login_cookie(client):
    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "You are signed out.", "data": None}
    assert f'{SESSION_COOKIE}=""' in cookie_header(response, SESSION_COOKIE)


# --- The real Google calls, with a fake HTTP transport -----------------------

def use_fake_transport(monkeypatch, handler):
    real_client = httpx2.AsyncClient
    monkeypatch.setattr(google_oauth.httpx2, "AsyncClient",
                        lambda **kwargs: real_client(transport=httpx2.MockTransport(handler), **kwargs))


def test_exchange_code_posts_the_code_and_returns_tokens(monkeypatch):
    sent = {}

    def handler(request):
        sent["url"] = str(request.url)
        sent["form"] = parse_qs(request.content.decode())
        return httpx2.Response(200, json={"access_token": "a", "refresh_token": "r"})

    use_fake_transport(monkeypatch, handler)
    tokens = asyncio.run(google_oauth.exchange_code("the-code"))
    assert tokens == {"access_token": "a", "refresh_token": "r"}
    assert sent["url"] == google_oauth.TOKEN_URL
    assert sent["form"]["code"] == ["the-code"]
    assert sent["form"]["grant_type"] == ["authorization_code"]
    assert sent["form"]["client_secret"] == ["test-client-secret"]


def test_exchange_code_error_never_shows_the_secret(monkeypatch):
    use_fake_transport(monkeypatch, lambda request: httpx2.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(google_oauth.GoogleAuthError) as info:
        asyncio.run(google_oauth.exchange_code("used-code"))
    assert "invalid_grant" in str(info.value)
    assert "test-client-secret" not in str(info.value)


def test_google_unreachable(monkeypatch):
    def handler(request):
        raise httpx2.ConnectError("no network")

    use_fake_transport(monkeypatch, handler)
    with pytest.raises(google_oauth.GoogleAuthError):
        asyncio.run(google_oauth.exchange_code("code"))
    with pytest.raises(google_oauth.GoogleAuthError):
        asyncio.run(google_oauth.fetch_profile("token"))


def test_fetch_profile_sends_the_access_token(monkeypatch):
    def handler(request):
        assert request.headers["authorization"] == "Bearer the-token"
        return httpx2.Response(200, json=PROFILE)

    use_fake_transport(monkeypatch, handler)
    assert asyncio.run(google_oauth.fetch_profile("the-token"))["sub"] == "google-123"
