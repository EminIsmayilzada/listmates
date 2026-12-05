"""Group meetings with Google Meet (issue #15): POST /groups/{id}/meetings.

Google is faked with an httpx2 MockTransport: no internet, no real tokens.
"""
import json
from datetime import datetime, timedelta

import httpx2
import pytest
from conftest import auth

from app import google_api
from app.config import TIMEZONE, settings
from app.envelope import ApiError
from app.google_oauth import TOKEN_URL
from app.models import Follow, Notification, User
from app.validation import check_meeting_body

MEETING_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events?conferenceDataVersion=1&sendUpdates=all"


class FakeGoogle:
    """Google's token endpoint and Calendar API; records the Calendar requests."""

    def __init__(self):
        self.token_status, self.token_body = 200, {"access_token": "fake-access", "expires_in": 3599}
        self.calendar_status = 200
        self.requests: list[tuple[str, str, dict]] = []  # (method, url, JSON body)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == TOKEN_URL:
            return httpx2.Response(self.token_status, json=self.token_body)
        body = json.loads(request.content)
        self.requests.append((request.method, str(request.url), body))
        if self.calendar_status != 200:
            return httpx2.Response(self.calendar_status, json={"error": {"code": self.calendar_status}})
        return httpx2.Response(200, json={
            "id": "evt_meet", "htmlLink": "https://www.google.com/calendar/event?eid=abc",
            "hangoutLink": "https://meet.google.com/abc-defg-hij", **body,
        })


@pytest.fixture
def google(monkeypatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://listmates.test")
    return fake


def connect(client, user_id, token):
    async def save():
        await User.get_motor_collection().update_one({"_id": user_id}, {"$set": {"googleRefreshToken": token}})
    client.portal.call(save)


@pytest.fixture
def group_id(client, google):
    """user-a leads "Study group" with user-b and user-c. user-b (a member) has Google connected."""
    async def setup():
        await User(id="user-c", name="Kamran Aliyev", email="user-c@listmates.test").insert()
        for member in ("user-b", "user-c"):
            await Follow(followerId=member, followingId="user-a", status="accepted").insert()
    client.portal.call(setup)
    response = client.post("/api/v1/groups", json={"name": "Study group", "memberIds": ["user-b", "user-c"]},
                           headers=auth("a"))
    assert response.status_code == 201, response.text
    connect(client, "user-b", "refresh-b")
    return response.json()["data"]["id"]


def later(days=2, hour=15, minute=0) -> str:
    """A Baku time `days` from now, as the API wants it ("YYYY-MM-DDTHH:MM")."""
    day = datetime.now(TIMEZONE).date() + timedelta(days=days)
    return f"{day.isoformat()}T{hour:02d}:{minute:02d}"


def schedule(client, group_id, who="b", **changes):
    body = {"title": "Sprint planning", "start": later(), "durationMinutes": 45, **changes}
    return client.post(f"/api/v1/groups/{group_id}/meetings", json=body, headers=auth(who))


def meeting_notes(client):
    return client.portal.call(lambda: Notification.find({"type": "meeting"}).sort("+userId").to_list())


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


# --- Success ------------------------------------------------------------------------------------

def test_member_schedules_a_meeting(client, group_id, google):
    start = later(days=3, hour=9, minute=30)
    response = schedule(client, group_id, start=start, title="  Sprint planning  ", durationMinutes=90)

    assert response.status_code == 201, response.text
    day = start[:10]
    assert response.json()["data"] == {
        "eventId": "evt_meet",
        "meetLink": "https://meet.google.com/abc-defg-hij",
        "htmlLink": "https://www.google.com/calendar/event?eid=abc",
        "start": f"{day}T09:30:00+04:00",
        "end": f"{day}T11:00:00+04:00",
    }


def test_event_sent_to_google(client, group_id, google):
    start = later(days=3, hour=9, minute=30)
    schedule(client, group_id, start=start)

    [(method, url, body)] = google.requests
    assert (method, url) == ("POST", MEETING_URL)
    assert body["summary"] == "Sprint planning"
    assert body["description"] == f"Meeting of the ListMates group 'Study group': https://listmates.test/groups/{group_id}"
    assert body["start"] == {"dateTime": f"{start}:00", "timeZone": "Asia/Baku"}
    assert body["end"] == {"dateTime": f"{start[:10]}T10:15:00", "timeZone": "Asia/Baku"}
    assert body["attendees"] == [{"email": "user-a@listmates.test"}, {"email": "user-b@listmates.test"},
                                 {"email": "user-c@listmates.test"}]
    create = body["conferenceData"]["createRequest"]
    assert create["conferenceSolutionKey"] == {"type": "hangoutsMeet"}
    assert len(create["requestId"]) == 32


def test_each_meeting_gets_a_new_request_id(client, group_id, google):
    schedule(client, group_id)
    schedule(client, group_id)
    first, second = (body["conferenceData"]["createRequest"]["requestId"] for _, _, body in google.requests)
    assert first != second


def test_other_members_are_notified(client, group_id, google):
    start = later(days=3, hour=9, minute=30)
    schedule(client, group_id, start=start)
    moment = datetime.strptime(start, "%Y-%m-%dT%H:%M")
    when = f"{moment:%a} {moment.day} {moment:%b} at 09:30"
    notes = meeting_notes(client)
    assert [(n.userId, n.actorId, n.groupId, n.url) for n in notes] == [
        ("user-a", "user-b", group_id, "https://meet.google.com/abc-defg-hij"),
        ("user-c", "user-b", group_id, "https://meet.google.com/abc-defg-hij"),
    ]  # not user-b, who scheduled it
    assert notes[0].text == f"Leyla Hasanova scheduled 'Sprint planning' on {when}"
    # The bell links straight to the Meet room.
    bell = client.get("/api/v1/notifications", headers=auth("a")).json()["data"]
    assert bell[0]["link"] == "https://meet.google.com/abc-defg-hij"


def test_meet_link_from_entry_points(client, group_id, google, monkeypatch):
    def answer(request):
        if str(request.url) == TOKEN_URL:
            return httpx2.Response(200, json={"access_token": "fake-access", "expires_in": 3599})
        return httpx2.Response(200, json={"id": "evt2", "conferenceData": {"entryPoints": [
            {"entryPointType": "phone", "uri": "tel:+1-555"},
            {"entryPointType": "video", "uri": "https://meet.google.com/xyz"}]}})
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(answer)))
    data = schedule(client, group_id).json()["data"]
    assert (data["meetLink"], data["htmlLink"]) == ("https://meet.google.com/xyz", None)


# --- Who may schedule ---------------------------------------------------------------------------

def test_non_member_gets_404(client, group_id, google):
    connect(client, "admin", "refresh-admin")
    assert error(schedule(client, group_id, who="admin")) == (404, "GROUP_NOT_FOUND")
    assert google.requests == []


def test_unknown_or_bad_group_id(client, group_id):
    assert error(schedule(client, "0" * 24)) == (404, "GROUP_NOT_FOUND")
    assert error(schedule(client, "not-an-id")) == (400, "VALIDATION_ERROR")


def test_needs_sign_in(client, group_id):
    response = client.post(f"/api/v1/groups/{group_id}/meetings", json={})
    assert error(response) == (401, "AUTH_REQUIRED")


def test_404_comes_before_body_checks(client, group_id):
    response = client.post(f"/api/v1/groups/{group_id}/meetings", json={"title": ""}, headers=auth("admin"))
    assert error(response) == (404, "GROUP_NOT_FOUND")


# --- Body ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes, field", [
    ({"title": "ab"}, "title"),
    ({"title": "x" * 81}, "title"),
    ({"title": "   ab   "}, "title"),  # 2 characters once trimmed
    ({"title": 5}, "title"),
    ({"start": "2026-12-20 15:00"}, "start"),
    ({"start": "2026-02-30T10:00"}, "start"),
    ({"start": "2026-12-20T25:00"}, "start"),
    ({"start": "2026-12-20T15:00:00"}, "start"),
    ({"start": None}, "start"),
    ({"durationMinutes": 14}, "durationMinutes"),
    ({"durationMinutes": 241}, "durationMinutes"),
    ({"durationMinutes": 30.5}, "durationMinutes"),
    ({"durationMinutes": "30"}, "durationMinutes"),
    ({"durationMinutes": True}, "durationMinutes"),
    ({"room": "A1"}, "room"),
])
def test_bad_body_is_400(client, group_id, google, changes, field):
    response = schedule(client, group_id, **changes)
    assert error(response) == (400, "VALIDATION_ERROR")
    assert field in [detail["field"] for detail in response.json()["error"]["details"]]
    assert google.requests == []


def test_missing_fields_are_all_reported(client, group_id):
    response = client.post(f"/api/v1/groups/{group_id}/meetings", json={}, headers=auth("b"))
    assert sorted(d["field"] for d in response.json()["error"]["details"]) == ["durationMinutes", "start", "title"]


def test_not_json_is_400(client, group_id):
    response = client.post(f"/api/v1/groups/{group_id}/meetings", content="nope", headers=auth("b"))
    assert error(response) == (400, "INVALID_JSON")


def test_past_start_is_400(client, group_id, google):
    response = schedule(client, group_id, start=later(days=-1))
    assert error(response) == (400, "VALIDATION_ERROR")
    assert response.json()["error"]["details"] == [{"field": "start", "message": "start must be in the future."}]
    assert google.requests == []


def test_start_is_read_in_baku_time():
    now = datetime(2026, 12, 20, 15, 0, tzinfo=TIMEZONE)
    body = {"title": "Plan", "durationMinutes": 30}
    assert check_meeting_body({**body, "start": "2026-12-20T15:01"}, now)["start"] == \
        datetime(2026, 12, 20, 15, 1, tzinfo=TIMEZONE)
    with pytest.raises(ApiError):
        check_meeting_body({**body, "start": "2026-12-20T15:00"}, now)  # exactly now is not the future


def test_body_is_documented(client):
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/groups/{group_id}/meetings"]["post"]
    content = operation["requestBody"]["content"]["application/json"]
    assert operation["requestBody"]["required"] is True
    assert content["schema"]["required"] == ["title", "start", "durationMinutes"]
    assert content["schema"]["properties"]["durationMinutes"] == {"type": "integer", "minimum": 15, "maximum": 240}
    assert content["example"]["durationMinutes"] == 45


# --- Google problems ----------------------------------------------------------------------------

def test_refused_token_is_409_and_asks_to_reconnect(client, group_id, google):
    google.token_status, google.token_body = 400, {"error": "invalid_grant"}
    assert error(schedule(client, group_id)) == (409, "GOOGLE_RECONNECT_NEEDED")
    assert client.portal.call(User.get, "user-b").googleReconnectNeeded is True
    assert meeting_notes(client) == []


def test_calendar_not_connected_is_409(client, group_id, google):
    response = schedule(client, group_id, who="a")  # user-a never connected Google Calendar
    assert error(response) == (409, "CALENDAR_NOT_CONNECTED")
    assert response.json()["error"]["message"] == "Connect Google Calendar in Settings to schedule meetings."
    assert google.requests == []
    assert meeting_notes(client) == []


def test_google_error_is_503(client, group_id, google):
    google.calendar_status = 500
    assert error(schedule(client, group_id)) == (503, "GOOGLE_UNAVAILABLE")
    assert meeting_notes(client) == []


def test_google_unreachable_is_503(client, group_id, google, monkeypatch):
    def offline(request):
        raise httpx2.ConnectError("offline", request=request)
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(offline)))
    assert error(schedule(client, group_id)) == (503, "GOOGLE_UNAVAILABLE")


def test_google_not_set_up_is_503(client, group_id, google, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    assert error(schedule(client, group_id)) == (503, "GOOGLE_UNAVAILABLE")
