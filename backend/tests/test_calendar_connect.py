"""Connect and disconnect Google Calendar (issues #14, #15).

GET /auth/google/calendar/connect -> Google -> GET /auth/google/callback (shared with sign-in), and
POST /me/calendar/disconnect. Google is always faked: google_oauth.exchange_code and fetch_profile
are replaced (OAuthFake), and app/google_api.py's HTTP client answers from GoogleFake (token
refresh, revoke and the Calendar events API). No internet, no real tokens.
"""
import logging
from urllib.parse import parse_qs, urlparse

import httpx2
import jwt
import pytest

from app import google_api, google_oauth
from app.config import settings
from app.google_oauth import CALENDAR_SCOPE, TOKEN_URL
from app.models import TodoList, User
from app.validation import check_next_path
from conftest import auth

LOGIN = "/api/v1/auth/google/login"
CONNECT = "/api/v1/auth/google/calendar/connect"
CALLBACK = "/api/v1/auth/google/callback"
DISCONNECT = "/api/v1/me/calendar/disconnect"
FRONTEND = "http://frontend.test"
EVENTS_URL = google_api.CALENDAR_EVENTS_URL
TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

# user-a (a seed user) signs in with this Google account, which links it to user-a by email.
PROFILE = {"sub": "google-aysel", "email": "user-a@listmates.test", "email_verified": True,
           "name": "Aysel Mammadova", "picture": None}
CALENDAR_TOKENS = {"access_token": "calendar-access", "refresh_token": "calendar-refresh", "expires_in": 3599,
                   "scope": f"openid https://www.googleapis.com/auth/userinfo.email {CALENDAR_SCOPE}"}


class OAuthFake:
    """Stands in for google_oauth.exchange_code and fetch_profile; records the codes it got."""

    def __init__(self, monkeypatch):
        self.tokens = {"access_token": "sign-in-access", "expires_in": 3599, "scope": "openid email profile"}
        self.profile = dict(PROFILE)
        self.fail = False
        self.codes: list[str] = []
        monkeypatch.setattr(google_oauth, "exchange_code", self.exchange_code)
        monkeypatch.setattr(google_oauth, "fetch_profile", self.fetch_profile)

    async def exchange_code(self, code):
        self.codes.append(code)
        if self.fail:
            raise google_oauth.GoogleAuthError("Google refused the code (400, invalid_grant)")
        return dict(self.tokens)

    async def fetch_profile(self, access_token):
        return dict(self.profile)


class GoogleFake:
    """Google's token, revoke and Calendar events endpoints, as app/google_api.py calls them."""

    def __init__(self):
        self.revoked: list[str] = []
        self.revoke_status = 200
        self.revoke_unreachable = False
        self.events: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []  # (method, url) of the Calendar calls
        self.created = 0
        self.refreshes = 0

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == TOKEN_URL:
            self.refreshes += 1
            return httpx2.Response(200, json={"access_token": f"access-{self.refreshes}", "expires_in": 3599})
        if url == google_api.REVOKE_URL:
            if self.revoke_unreachable:
                raise httpx2.ConnectError("no network", request=request)
            self.revoked.append(parse_qs(request.content.decode())["token"][0])
            return httpx2.Response(self.revoke_status, json={} if self.revoke_status == 200 else
                                   {"error": "invalid_token"})
        self.calls.append((request.method, url))
        body = httpx2.Response(200, content=request.content).json() if request.content else None
        if request.method == "POST" and url == EVENTS_URL:
            self.created += 1
            event_id = f"evt{self.created}"
            self.events[event_id] = body
            return httpx2.Response(200, json={"id": event_id, **body})
        event_id = url.removeprefix(EVENTS_URL + "/")
        if event_id not in self.events:
            return httpx2.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND"}})
        if request.method == "PATCH":
            self.events[event_id] = {**self.events[event_id], **body}
            return httpx2.Response(200, json={"id": event_id, **self.events[event_id]})
        if request.method == "DELETE":
            del self.events[event_id]
            return httpx2.Response(204)
        return httpx2.Response(405)

    def methods(self) -> list[str]:
        return [method for method, _ in self.calls]


@pytest.fixture(autouse=True)
def google_settings(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "http://testserver" + CALLBACK)
    monkeypatch.setattr(settings, "JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "FRONTEND_URL", FRONTEND)


@pytest.fixture
def oauth(monkeypatch) -> OAuthFake:
    return OAuthFake(monkeypatch)


@pytest.fixture
def google(monkeypatch) -> GoogleFake:
    fake = GoogleFake()
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    return fake


def query_of(location: str) -> dict:
    return {key: values[0] for key, values in parse_qs(urlparse(location).query).items()}


def sign_in(client, oauth: OAuthFake) -> None:
    """Sign in with Google like a browser; the test client keeps the login cookie."""
    state = query_of(client.get(LOGIN, follow_redirects=False).headers["location"])["state"]
    response = client.get(CALLBACK, params={"code": "sign-in-code", "state": state}, follow_redirects=False)
    assert response.headers["location"] == FRONTEND + "/"


def start_connect(client, headers=None, **params) -> str:
    """Open the connect endpoint and return the state sent to Google."""
    response = client.get(CONNECT, params=params, headers=headers, follow_redirects=False)
    assert response.status_code == 302, response.text
    return query_of(response.headers["location"])["state"]


def finish_connect(client, oauth: OAuthFake, state: str, headers=None, tokens=CALENDAR_TOKENS):
    oauth.tokens = dict(tokens)
    return client.get(CALLBACK, params={"code": "calendar-code", "state": state}, headers=headers,
                      follow_redirects=False)


def connect_calendar(client, oauth: OAuthFake, **params):
    """Signed in already: the whole connect flow. Returns the callback's response."""
    return finish_connect(client, oauth, start_connect(client, **params))


def user_a(client) -> User:
    return client.portal.call(User.get, "user-a")


def set_user_a(client, **fields) -> None:
    async def save():
        await User.get_motor_collection().update_one({"_id": "user-a"}, {"$set": fields})
    client.portal.call(save)


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


# --- GET /auth/google/calendar/connect -----------------------------------------------------------

def test_connect_redirects_to_google_for_calendar(client, oauth):
    sign_in(client, oauth)
    response = client.get(CONNECT, params={"next": "/lists/abc"}, follow_redirects=False)

    assert response.status_code == 302
    url = urlparse(response.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == google_oauth.AUTHORIZE_URL
    params = query_of(response.headers["location"])
    assert params["scope"].split() == ["openid", "email", CALENDAR_SCOPE]
    assert params["access_type"] == "offline"
    assert params["prompt"] == "consent"
    assert params["include_granted_scopes"] == "true"
    assert params["login_hint"] == "user-a@listmates.test"
    assert params["redirect_uri"] == "http://testserver" + CALLBACK  # the same one as sign-in
    assert params["client_id"] == "test-client-id.apps.googleusercontent.com"
    assert len(params["state"]) >= 32

    header = next(h for h in response.headers.get_list("set-cookie") if h.startswith("listmates_oauth_state="))
    assert "httponly" in header.lower() and "path=/api/v1/auth/google" in header.lower()
    flow = jwt.decode(header.split(";")[0].split("=", 1)[1], TEST_JWT_SECRET, algorithms=["HS256"])
    assert flow == {**flow, "flow": "calendar", "uid": "user-a", "next": "/lists/abc", "state": params["state"]}


def test_connect_comes_back_to_settings_by_default(client, oauth):
    sign_in(client, oauth)
    response = connect_calendar(client, oauth)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=connected"


def test_connect_with_a_mock_token_in_development(client):
    response = client.get(CONNECT, headers=auth("b"), follow_redirects=False)
    assert response.status_code == 302
    assert query_of(response.headers["location"])["login_hint"] == "user-b@listmates.test"


def test_connect_needs_sign_in(client):
    response = client.get(CONNECT, params={"next": "https://evil.test"}, follow_redirects=False)
    assert error(response) == (401, "AUTH_REQUIRED")  # 401 comes before the 400 for next


@pytest.mark.parametrize("next_path", [
    "https://evil.test/x", "//evil.test", "/\\evil.test", "settings", "", "javascript:alert(1)",
    "/settings#x", "/set tings", "/a\nb", "/" + "a" * 200,
])
def test_connect_refuses_a_next_that_is_not_a_path_here(client, next_path):
    response = client.get(CONNECT, params={"next": next_path}, headers=auth("a"), follow_redirects=False)
    assert error(response) == (400, "VALIDATION_ERROR")
    assert response.json()["error"]["details"][0]["field"] == "next"


@pytest.mark.parametrize("next_path", ["/", "/settings", "/lists/abc123", "/groups/g1?tab=meetings", "/a%20b"])
def test_next_path_accepts_paths_on_this_site(next_path):
    assert check_next_path(next_path) == next_path
    assert check_next_path(None) == "/settings"


def test_connect_without_google_settings_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    response = client.get(CONNECT, headers=auth("a"), follow_redirects=False)
    assert error(response) == (503, "GOOGLE_NOT_CONFIGURED")


# --- The callback of a connect -------------------------------------------------------------------

def test_connected_stores_the_token(client, oauth, google):
    sign_in(client, oauth)
    set_user_a(client, googleRefreshToken="old-refresh", googleReconnectNeeded=True)
    response = connect_calendar(client, oauth, next="/lists/abc")

    assert response.status_code == 302
    assert response.headers["location"] == FRONTEND + "/lists/abc?calendar=connected"
    assert oauth.codes == ["sign-in-code", "calendar-code"]
    user = user_a(client)
    assert user.googleRefreshToken == "calendar-refresh"
    assert user.googleReconnectNeeded is False
    assert google.revoked == []
    me = client.get("/api/v1/auth/me").json()["data"]
    assert me["calendarConnected"] is True and me["googleReconnectNeeded"] is False
    assert 'listmates_oauth_state=""' in response.headers["set-cookie"]


def test_connected_keeps_the_query_of_next(client, oauth, google):
    sign_in(client, oauth)
    response = connect_calendar(client, oauth, next="/groups/g1?tab=meetings")
    assert response.headers["location"] == FRONTEND + "/groups/g1?tab=meetings&calendar=connected"


def test_connected_drops_the_cached_access_token(client, oauth, google):
    sign_in(client, oauth)
    set_user_a(client, googleRefreshToken="old-refresh")
    assert client.portal.call(google_api.get_access_token, "user-a") == "access-1"  # for the old grant
    connect_calendar(client, oauth)
    # The sync after connecting had to get a new one: the old one was dropped.
    assert google_api._cache["user-a"].access_token == "access-2"


def test_unticked_calendar_is_denied_and_nothing_is_stored(client, oauth, google):
    sign_in(client, oauth)
    tokens = {**CALENDAR_TOKENS, "scope": "openid https://www.googleapis.com/auth/userinfo.email"}
    response = finish_connect(client, oauth, start_connect(client), tokens=tokens)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=denied"
    assert user_a(client).googleRefreshToken is None
    assert google.calls == []
    assert client.get("/api/v1/auth/me").json()["data"]["calendarConnected"] is False


def test_cancel_on_googles_screen_is_denied(client, oauth):
    sign_in(client, oauth)
    state = start_connect(client)
    response = client.get(CALLBACK, params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=denied"
    assert oauth.codes == ["sign-in-code"]


def test_another_google_account_is_wrong_account(client, oauth, google):
    sign_in(client, oauth)
    state = start_connect(client)
    oauth.profile.update(sub="google-someone-else", email="someone@example.com")
    response = finish_connect(client, oauth, state)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=wrong_account"
    assert user_a(client).googleRefreshToken is None
    assert google.revoked == []  # that account may be another user's: its connection is not ended
    assert google.calls == []


def test_a_user_who_never_used_google_sign_in_is_wrong_account(client, oauth):
    """user-b (mock token, no googleSub) can't connect a Google account it never signed in with."""
    state = start_connect(client, headers=auth("b"))
    response = finish_connect(client, oauth, state, headers=auth("b"))
    assert response.headers["location"] == FRONTEND + "/settings?calendar=wrong_account"
    assert client.portal.call(User.get, "user-b").googleRefreshToken is None


def test_callback_without_a_session_is_refused(client, oauth):
    state = start_connect(client, headers=auth("a"))  # started with a mock token, no login cookie
    response = finish_connect(client, oauth, state)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=failed"
    assert oauth.codes == []  # refused before the code is used
    assert user_a(client).googleRefreshToken is None


def test_callback_for_another_user_is_refused(client, oauth):
    sign_in(client, oauth)
    state = start_connect(client)  # started by user-a
    response = finish_connect(client, oauth, state, headers=auth("b"))  # finished as user-b
    assert response.headers["location"] == FRONTEND + "/settings?calendar=failed"
    assert oauth.codes == ["sign-in-code"]
    assert user_a(client).googleRefreshToken is None
    assert client.portal.call(User.get, "user-b").googleRefreshToken is None


def test_wrong_state_is_refused(client, oauth):
    sign_in(client, oauth)
    start_connect(client)
    response = finish_connect(client, oauth, "not-the-state-we-sent")
    assert response.headers["location"] == FRONTEND + "/settings?calendar=failed"
    assert oauth.codes == ["sign-in-code"]


def test_google_refusing_the_code_fails(client, oauth, caplog):
    sign_in(client, oauth)
    state = start_connect(client)
    oauth.fail = True
    with caplog.at_level(logging.WARNING, logger="listmates"):
        response = finish_connect(client, oauth, state)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=failed"
    assert user_a(client).googleRefreshToken is None
    assert "calendar-refresh" not in caplog.text


def test_no_refresh_token_from_google_fails(client, oauth):
    sign_in(client, oauth)
    tokens = {key: value for key, value in CALENDAR_TOKENS.items() if key != "refresh_token"}
    response = finish_connect(client, oauth, start_connect(client), tokens=tokens)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=failed"
    assert user_a(client).googleRefreshToken is None


def test_a_sign_in_state_cookie_does_not_connect_calendar(client, oauth):
    """A sign-in callback stays a sign-in: it never stores a Calendar token."""
    state = query_of(client.get(LOGIN, follow_redirects=False).headers["location"])["state"]
    response = finish_connect(client, oauth, state)
    assert response.headers["location"] == FRONTEND + "/"
    assert user_a(client).googleRefreshToken is None


# --- The sync after connecting -------------------------------------------------------------------

def make_list(client, items) -> dict:
    response = client.post("/api/v1/lists", json={"title": "Exams", "visibility": "personal", "items": items},
                           headers=auth("a"))
    assert response.status_code == 201, response.text
    return response.json()["data"]


def due_items_of_user_a(client) -> list[tuple[str, str, str | None]]:
    """(list ID, item ID, calendarEventId) of every task with a due date in user-a's lists."""
    lists = client.portal.call(lambda: TodoList.find({"ownerId": "user-a"}).to_list())
    return [(doc.id, item.id, item.calendarEventId) for doc in lists for item in doc.items if item.dueDate]


def test_connect_gives_every_dated_task_an_event_without_duplicates(client, oauth, google):
    sign_in(client, oauth)
    exams = make_list(client, [{"text": "Physics exam", "dueDate": "2026-12-20"},
                               {"text": "Maths exam", "dueDate": "2026-12-22"},
                               {"text": "Buy pens"}])
    assert google.calls == []  # not connected yet: the list's own sync did nothing

    # Physics already has an event from an earlier connection.
    physics = exams["items"][0]["id"]
    google.events["evt-old"] = {"summary": "Physics exam"}

    async def give_event():
        await TodoList.get_motor_collection().update_one(
            {"_id": exams["id"], "items.id": physics}, {"$set": {"items.$.calendarEventId": "evt-old"}})
    client.portal.call(give_event)

    connect_calendar(client, oauth)  # TestClient runs the background sync before it returns

    due = due_items_of_user_a(client)
    assert all(event_id for _, _, event_id in due)  # every dated task now has an event
    assert len({event_id for _, _, event_id in due}) == len(due)  # one each
    assert len(google.events) == len(due)
    assert google.methods().count("POST") == len(due) - 1  # Physics was updated, not made again
    assert ("PATCH", f"{EVENTS_URL}/evt-old") in google.calls
    assert "evt-old" in {event_id for _, _, event_id in due}

    # Connecting again makes no new events.
    google.calls.clear()
    connect_calendar(client, oauth)
    assert "POST" not in google.methods()
    assert len(google.events) == len(due)


def test_connect_sync_leaves_other_users_lists_alone(client, oauth, google):
    response = client.post("/api/v1/lists", json={"title": "B's", "visibility": "personal",
                                                  "items": [{"text": "B's exam", "dueDate": "2026-12-20"}]},
                           headers=auth("b"))
    assert response.status_code == 201
    sign_in(client, oauth)
    connect_calendar(client, oauth)
    assert all(body["summary"] != "B's exam" for body in google.events.values())


def test_a_failing_sync_does_not_break_the_connect(client, oauth, monkeypatch):
    """Google's Calendar API is offline (conftest): the token is still saved and the user sees connected."""
    sign_in(client, oauth)
    make_list(client, [{"text": "Physics exam", "dueDate": "2026-12-20"}])
    response = connect_calendar(client, oauth)
    assert response.headers["location"] == FRONTEND + "/settings?calendar=connected"
    assert user_a(client).googleRefreshToken == "calendar-refresh"


# --- POST /me/calendar/disconnect ----------------------------------------------------------------

def test_disconnect_revokes_and_forgets_the_token(client, google):
    set_user_a(client, googleRefreshToken="refresh-a", googleReconnectNeeded=True)
    google.events["evt1"] = {"summary": "Physics exam"}

    response = client.post(DISCONNECT, headers=auth("a"))

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True and body["message"] == "Google Calendar disconnected."
    assert body["data"]["id"] == "user-a"
    assert body["data"]["calendarConnected"] is False
    assert body["data"]["googleReconnectNeeded"] is False
    assert "refresh-a" not in response.text
    assert google.revoked == ["refresh-a"]
    assert user_a(client).googleRefreshToken is None
    assert google.events == {"evt1": {"summary": "Physics exam"}}  # events stay in their calendar
    assert google.calls == []


def test_disconnect_forgets_the_cached_access_token(client, google):
    set_user_a(client, googleRefreshToken="refresh-a")
    client.portal.call(google_api.get_access_token, "user-a")
    assert "user-a" in google_api._cache
    client.post(DISCONNECT, headers=auth("a"))
    assert "user-a" not in google_api._cache


@pytest.mark.parametrize("problem", ["refused", "unreachable"])
def test_disconnect_works_when_revoking_fails(client, google, caplog, problem):
    set_user_a(client, googleRefreshToken="refresh-a")
    if problem == "refused":
        google.revoke_status = 400
    else:
        google.revoke_unreachable = True
    with caplog.at_level(logging.WARNING, logger="listmates"):
        response = client.post(DISCONNECT, headers=auth("a"))
    assert response.status_code == 200
    assert user_a(client).googleRefreshToken is None
    assert "revok" in caplog.text.lower()  # "Revoking ... failed" or "refused to revoke"
    assert "refresh-a" not in caplog.text  # the token is never logged


def test_disconnect_without_a_token(client, google):
    response = client.post(DISCONNECT, headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"]["calendarConnected"] is False
    assert google.revoked == []


def test_disconnect_needs_sign_in(client):
    assert error(client.post(DISCONNECT)) == (401, "AUTH_REQUIRED")


def test_after_disconnect_new_due_dates_are_not_synced(client, google):
    set_user_a(client, googleRefreshToken="refresh-a")
    client.post(DISCONNECT, headers=auth("a"))
    make_list(client, [{"text": "Physics exam", "dueDate": "2026-12-20"}])
    assert google.calls == []


def test_meetings_need_calendar_again_after_disconnect(client, google):
    set_user_a(client, googleRefreshToken="refresh-a")
    client.post(DISCONNECT, headers=auth("a"))
    group = client.post("/api/v1/groups", json={"name": "Solo"}, headers=auth("a")).json()["data"]
    response = client.post(f"/api/v1/groups/{group['id']}/meetings",
                           json={"title": "Plan", "start": "2030-01-10T15:00", "durationMinutes": 30},
                           headers=auth("a"))
    assert error(response) == (409, "CALENDAR_NOT_CONNECTED")


# --- calendarConnected in the own-user API -------------------------------------------------------

@pytest.mark.parametrize("token, reconnect, connected", [
    (None, False, False),
    ("refresh-a", False, True),
    ("refresh-a", True, False),  # Google refused it: the reconnect banner shows instead
])
def test_me_says_whether_calendar_is_connected(client, token, reconnect, connected):
    set_user_a(client, googleRefreshToken=token, googleReconnectNeeded=reconnect)
    response = client.get("/api/v1/auth/me", headers=auth("a"))
    data = response.json()["data"]
    assert data["calendarConnected"] is connected
    assert data["googleReconnectNeeded"] is reconnect
    assert "googleRefreshToken" not in data and "refresh-a" not in response.text


def test_profile_update_returns_calendar_connected(client):
    set_user_a(client, googleRefreshToken="refresh-a")
    response = client.patch("/api/v1/me", json={"bio": "Hi"}, headers=auth("a"))
    assert response.json()["data"]["calendarConnected"] is True
    assert "refresh-a" not in response.text


# --- google_oauth helpers ------------------------------------------------------------------------

def test_granted_calendar_reads_googles_scope_list():
    assert google_oauth.granted_calendar(CALENDAR_TOKENS) is True
    assert google_oauth.granted_calendar({"scope": "openid email"}) is False
    assert google_oauth.granted_calendar({"scope": CALENDAR_SCOPE + ".readonly"}) is False
    assert google_oauth.granted_calendar({}) is False


def test_revoke_posts_the_token(client, google):
    assert client.portal.call(google_api.revoke, "some-token") is True
    assert google.revoked == ["some-token"]
    google.revoke_status = 400
    assert client.portal.call(google_api.revoke, "some-token") is False
