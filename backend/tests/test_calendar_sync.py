"""Google Calendar sync (issue #14): app/google_api.py and app/calendar_sync.py.

Google is faked with an httpx2 MockTransport (FakeGoogle): no internet, no real tokens.
TestClient runs the routes' background tasks before it returns, so each test sees the sync's result.
"""
import logging
from urllib.parse import parse_qs

import httpx2
import pytest
from conftest import auth

from app import calendar_sync, google_api, metrics, store
from app.config import settings
from app.google_oauth import TOKEN_URL
from app.models import Follow, User

EVENTS_URL = calendar_sync.EVENTS_URL


class FakeGoogle:
    """Answers Google's token endpoint and the Calendar events API, and records every request."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict | None]] = []  # (method, url, JSON body or token form)
        self.token_status, self.token_body = 200, {"access_token": "fake-access", "expires_in": 3599}
        self.calendar_status: int | None = None  # set to make every Calendar call fail with it
        self.events: dict[str, dict] = {}  # event ID -> body, the "calendar"
        self.created = 0

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == TOKEN_URL:
            self.calls.append(("TOKEN", url, {k: v[0] for k, v in parse_qs(request.content.decode()).items()}))
            return httpx2.Response(self.token_status, json=self.token_body)

        body = httpx2.Response(200, content=request.content).json() if request.content else None
        self.calls.append((request.method, url, body))
        if request.headers["Authorization"] != f"Bearer {self.token_body.get('access_token')}":
            return httpx2.Response(401, json={"error": {"code": 401, "status": "UNAUTHENTICATED"}})
        if self.calendar_status is not None:
            return httpx2.Response(self.calendar_status, json={"error": {"code": self.calendar_status,
                                                                          "status": "BACKEND_ERROR"}})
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

    def calendar_calls(self) -> list[tuple[str, str]]:
        return [(method, url) for method, url, _ in self.calls if method != "TOKEN"]

    def token_calls(self) -> list[dict]:
        return [form for method, _, form in self.calls if method == "TOKEN"]


@pytest.fixture
def google(monkeypatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://listmates.test/")
    metrics.reset()
    yield fake
    metrics.reset()


def connect(client, user_id="user-a", token="refresh-a"):
    """Give the user a stored Google refresh token, as a Google sign-in would."""
    async def save():
        await User.get_motor_collection().update_one({"_id": user_id}, {"$set": {"googleRefreshToken": token}})
    client.portal.call(save)


@pytest.fixture
def connected(client, google):
    connect(client)
    return client


def event_ids(client, list_id="list_301") -> dict:
    """{item ID: calendarEventId} as saved in MongoDB."""
    return {item["id"]: item["calendarEventId"]
            for item in client.portal.call(store.list_for_calendar, list_id)["items"]}


def create(client, items, title="Gifts", who="a", **extra):
    response = client.post("/api/v1/lists", json={"title": title, "items": items, **extra}, headers=auth(who))
    assert response.status_code == 201, response.text
    return response.json()["data"]


def put(client, lst, items, who="a"):
    body = {"title": lst["title"], "visibility": lst["visibility"], "groupId": lst["groupId"], "items": items}
    response = client.put(f"/api/v1/lists/{lst['id']}", json=body, headers=auth(who))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def reconnect_needed(client, user_id="user-a") -> bool:
    return client.portal.call(User.get, user_id).googleReconnectNeeded


# --- Create, update, delete ----------------------------------------------------------------

def test_new_due_date_creates_an_all_day_event(connected, google):
    lst = create(connected, [{"text": "Book for Leyla", "dueDate": "2026-12-20"}, {"text": "No date"}])

    assert google.calendar_calls() == [("POST", EVENTS_URL)]
    assert google.events["evt1"] == {
        "summary": "Book for Leyla",
        "description": "From your ListMates list 'Gifts': https://listmates.test/lists/list_301",
        "start": {"date": "2026-12-20"},
        "end": {"date": "2026-12-21"},  # all-day: Google's end date is exclusive
        "transparency": "transparent",
    }
    assert event_ids(connected) == {"item_1001": "evt1", "item_1002": None}
    assert all("calendarEventId" not in item for item in lst["items"])  # stays hidden in the API
    assert "calendarEventId" not in str(connected.get("/api/v1/lists/list_301", headers=auth("a")).json())


def test_token_refresh_sends_the_stored_refresh_token(connected, google):
    create(connected, [{"text": "Task", "dueDate": "2026-12-20"}])
    assert google.token_calls() == [{"client_id": "test-client-id", "client_secret": "test-client-secret",
                                     "refresh_token": "refresh-a", "grant_type": "refresh_token"}]


def test_due_date_added_by_put_creates_an_event(connected, google):
    lst = create(connected, [{"text": "Scarf"}])
    assert google.calendar_calls() == []
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-24"}])
    assert google.calendar_calls() == [("POST", EVENTS_URL)]
    assert event_ids(connected) == {"item_1001": "evt1"}


def test_changed_date_or_text_updates_the_event(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-22"}])
    put(connected, lst, [{"id": "item_1001", "text": "Red scarf", "dueDate": "2026-12-22"}])

    assert google.calendar_calls() == [("POST", EVENTS_URL), ("PATCH", f"{EVENTS_URL}/evt1"),
                                       ("PATCH", f"{EVENTS_URL}/evt1")]
    event = google.events["evt1"]
    assert (event["summary"], event["start"], event["end"]) == \
        ("Red scarf", {"date": "2026-12-22"}, {"date": "2026-12-23"})
    assert event_ids(connected) == {"item_1001": "evt1"}


def test_done_or_unchanged_tasks_keep_their_event(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}, {"text": "Card"}])
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-20", "done": True},
                         {"id": "item_1002", "text": "Card", "done": True}])
    assert google.calendar_calls() == [("POST", EVENTS_URL)]  # only the create
    assert "evt1" in google.events


def test_removed_due_date_deletes_the_event(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": None}])
    assert google.calendar_calls()[-1] == ("DELETE", f"{EVENTS_URL}/evt1")
    assert google.events == {}
    assert event_ids(connected) == {"item_1001": None}


def test_deleted_task_deletes_its_event(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}, {"text": "Card", "dueDate": "2026-12-21"}])
    put(connected, lst, [{"id": "item_1002", "text": "Card", "dueDate": "2026-12-21"}])
    assert google.calendar_calls()[-1] == ("DELETE", f"{EVENTS_URL}/evt1")
    assert list(google.events) == ["evt2"]


def test_deleting_the_list_deletes_its_events(connected, google):
    create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}, {"text": "Card", "dueDate": "2026-12-21"},
                       {"text": "No date"}])
    assert connected.delete("/api/v1/lists/list_301", headers=auth("a")).status_code == 200
    assert sorted(google.calendar_calls()[-2:]) == [("DELETE", f"{EVENTS_URL}/evt1"),
                                                    ("DELETE", f"{EVENTS_URL}/evt2")]
    assert google.events == {}


def test_event_deleted_in_google_is_made_again(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    google.events.clear()  # the owner deleted it in Google Calendar
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-22"}])
    assert google.calendar_calls()[-2:] == [("PATCH", f"{EVENTS_URL}/evt1"), ("POST", EVENTS_URL)]
    assert event_ids(connected) == {"item_1001": "evt2"}


def test_event_already_gone_counts_as_deleted(connected, google):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    google.events.clear()
    put(connected, lst, [{"id": "item_1001", "text": "Scarf"}])
    assert event_ids(connected) == {"item_1001": None}


def test_group_list_goes_to_the_owners_calendar_only(client, google):
    connect(client, "user-a", "refresh-a")
    connect(client, "user-b", "refresh-b")

    async def follow():
        await Follow(followerId="user-b", followingId="user-a", status="accepted").insert()
    client.portal.call(follow)
    group = client.post("/api/v1/groups", json={"name": "Study group", "memberIds": ["user-b"]},
                        headers=auth("a")).json()["data"]
    lst = create(client, [{"text": "Slides"}], title="Group project", visibility="group", groupId=group["id"])

    put(client, lst, [{"id": "item_1001", "text": "Slides", "dueDate": "2026-12-15"}], who="b")  # a member
    assert google.calendar_calls() == [("POST", EVENTS_URL)]
    assert [form["refresh_token"] for form in google.token_calls()] == ["refresh-a"]


# --- Who is not synced --------------------------------------------------------------------

def test_no_refresh_token_calls_nothing(client, google):
    create(client, [{"text": "Scarf", "dueDate": "2026-12-20"}])  # the seed users never used Google
    assert google.calls == []
    assert event_ids(client) == {"item_1001": None}


def test_no_dated_tasks_calls_nothing(connected, google):
    lst = create(connected, [{"text": "Scarf"}])
    put(connected, lst, [{"id": "item_1001", "text": "Red scarf"}, {"text": "Card"}])
    assert google.calls == []  # not even a token refresh


def test_invalid_grant_asks_the_user_to_reconnect(connected, google):
    google.token_status, google.token_body = 400, {"error": "invalid_grant", "error_description": "revoked"}
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])

    assert reconnect_needed(connected) is True
    assert connected.get("/api/v1/auth/me", headers=auth("a")).json()["data"]["googleReconnectNeeded"] is True
    assert google.calendar_calls() == []
    assert metrics.count("google_refresh_failed", minutes=5) == 0  # the user's state, not our failure

    # Google is not asked again until they sign in again.
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-21"}])
    assert len(google.token_calls()) == 1


def test_invalid_grant_does_not_undo_a_new_sign_in(connected, google):
    """The flag is set only if the refused token is still the stored one."""
    async def refused_then_new_token():
        account = await store.get_google_account("user-a")  # the refresh starts with refresh-a
        await User.get_motor_collection().update_one({"_id": "user-a"},
                                                     {"$set": {"googleRefreshToken": "refresh-new"}})
        await store.set_google_reconnect_needed("user-a", account["refreshToken"])
    connected.portal.call(refused_then_new_token)
    assert reconnect_needed(connected) is False


# --- Google errors never break saving -------------------------------------------------------

def test_calendar_error_does_not_break_the_put(connected, google, caplog):
    lst = create(connected, [{"text": "Scarf"}])
    google.calendar_status = 500
    with caplog.at_level(logging.WARNING, logger="listmates"):
        saved = put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-20"}])
    assert saved["items"][0]["dueDate"] == "2026-12-20"
    assert event_ids(connected) == {"item_1001": None}
    assert "Calendar sync for list_301 item item_1001 failed (GoogleApiError)" in caplog.text


def test_one_failing_task_does_not_stop_the_others(connected, google, monkeypatch):
    lst = create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}, {"text": "Card"}])

    def flaky(request):  # every PATCH fails with 500, everything else works
        if request.method == "PATCH":
            return httpx2.Response(500, json={"error": {"code": 500}})
        return google(request)
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(flaky)))
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-22"},
                         {"id": "item_1002", "text": "Card", "dueDate": "2026-12-23"}])
    assert event_ids(connected) == {"item_1001": "evt1", "item_1002": "evt2"}  # evt1 kept, evt2 made
    assert google.events["evt1"]["start"] == {"date": "2026-12-20"}  # its update failed


def test_token_error_does_not_break_saving_and_is_counted(connected, google, caplog):
    google.token_status, google.token_body = 500, {"error": "backend_error"}
    with caplog.at_level(logging.WARNING, logger="listmates"):
        create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    assert metrics.count("google_refresh_failed", minutes=5) == 1
    assert reconnect_needed(connected) is False
    assert "Calendar sync for list_301 failed (GoogleApiError)" in caplog.text


def test_unreachable_google_is_counted(connected, google, monkeypatch):
    def offline(request):
        raise httpx2.ConnectError("offline", request=request)
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(offline)))
    create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    assert metrics.count("google_refresh_failed", minutes=5) == 1


def test_logs_never_contain_tokens(connected, google, caplog):
    google.calendar_status = 500
    with caplog.at_level(logging.DEBUG):
        create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    assert caplog.text  # something was logged
    for secret in ("fake-access", "refresh-a", "test-client-secret"):
        assert secret not in caplog.text


# --- Access tokens ---------------------------------------------------------------------------

def test_access_token_is_cached_between_syncs(connected, google):
    create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    create(connected, [{"text": "Card", "dueDate": "2026-12-21"}], title="More gifts")
    assert len(google.token_calls()) == 1
    assert len(google.calendar_calls()) == 2


def test_access_token_is_refreshed_60_seconds_before_it_expires(connected, google):
    def token_at(moment):
        return connected.portal.call(google_api.get_access_token, "user-a", moment)

    assert token_at(1000.0) == "fake-access"
    assert token_at(1000.0 + 3599 - 61) == "fake-access"  # still cached
    assert len(google.token_calls()) == 1
    token_at(1000.0 + 3599 - 60)  # 60 s before expiry: a new one
    assert len(google.token_calls()) == 2


def test_rejected_access_token_is_refreshed_and_retried(connected, google):
    create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    google.token_body = {"access_token": "newer-access", "expires_in": 3599}  # the cached one stops working
    lst = {"id": "list_301", "title": "Gifts", "visibility": "personal", "groupId": None}
    put(connected, lst, [{"id": "item_1001", "text": "Scarf", "dueDate": "2026-12-22"}])
    assert len(google.token_calls()) == 2
    assert google.calendar_calls()[-2:] == [("PATCH", f"{EVENTS_URL}/evt1"), ("PATCH", f"{EVENTS_URL}/evt1")]
    assert google.events["evt1"]["start"] == {"date": "2026-12-22"}


def test_not_configured_server_calls_nothing(connected, google, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    create(connected, [{"text": "Scarf", "dueDate": "2026-12-20"}])
    assert google.calls == []
