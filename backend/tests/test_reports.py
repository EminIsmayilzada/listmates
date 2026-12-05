"""The AI monthly report (issue #22): app/reports.py, /api/v1/reports, the monthly job and
python -m app.seed --copy-activity-to. ask_json is mocked: no internet, no real key."""
import asyncio
import json
from datetime import date, datetime

import pytest

from app import ai, db, metrics, reports, seed
from app.config import TIMEZONE, settings
from app.models import ActivityEvent, Report, User
from app.routes import reports as report_routes
from app.scheduler import scheduler
from tests.conftest import auth

URL = "/api/v1/reports"
GOOD_ANSWER = {
    "headline": "A steady November",
    "observations": ["You completed 3 tasks.", "You missed 1 task.", "Your best day was Tuesday."],
    "comparison": "You completed 3 more tasks than in October.",
    "tips": ["Plan tomorrow tonight.", "Start with the smallest task.", "Keep your streak going."],
}


@pytest.fixture(autouse=True)
def frozen_months(monkeypatch):
    """It is December 2026 in Baku, so "last month" is November, whatever the machine's clock says."""
    monkeypatch.setattr(report_routes, "current_month", lambda: "2026-12")
    monkeypatch.setattr(report_routes, "last_month", lambda: "2026-11")
    metrics.reset()
    yield
    metrics.reset()


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace ask_json. `fake_ai.answer` is returned (an exception instance is raised instead)."""
    class FakeAi:
        calls: list[dict] = []
        answer: object = GOOD_ANSWER

    async def fake_ask_json(system, user, max_tokens=800):
        FakeAi.calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        if isinstance(FakeAi.answer, Exception):
            raise FakeAi.answer
        return FakeAi.answer

    FakeAi.calls = []
    monkeypatch.setattr(ai, "ask_json", fake_ask_json)
    return FakeAi


def baku(month: int, day: int, hour: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, tzinfo=TIMEZONE)


def add_events(client, user_id: str, *events: tuple[str, datetime]):
    async def save():
        await ActivityEvent.insert_many([ActivityEvent(userId=user_id, type=type_, itemId="item_1", createdAt=at)
                                         for type_, at in events])
    client.portal.call(save)


def november_activity(client, user_id="user-a"):
    add_events(client, user_id,
               ("task_completed", baku(11, 3)), ("task_completed", baku(11, 4)), ("task_completed", baku(11, 5)),
               ("task_missed", baku(11, 6)), ("task_created", baku(11, 2)),
               ("task_completed", baku(10, 20)))  # October: only in "previous"


def all_reports(client) -> list[Report]:
    async def find():
        return await Report.find_all().to_list()
    return client.portal.call(find)


# --- Generate now ------------------------------------------------------------

def test_create_then_replace(client, fake_ai):
    november_activity(client)
    first = client.post(f"{URL}/generate?month=2026-11", headers=auth("a"))
    assert first.status_code == 201
    assert first.headers["Location"] == "/api/v1/reports/2026-11"
    body = first.json()
    assert body["message"] == "Report for 2026-11 generated."
    report = body["data"]
    assert set(report) == {"month", "stats", "ai", "text", "createdAt", "updatedAt"}
    assert report["month"] == "2026-11"
    assert report["stats"]["tasksCompleted"] == 3
    assert report["stats"]["tasksMissed"] == 1
    assert report["stats"]["completionRate"] == 75
    assert report["stats"]["previous"]["tasksCompleted"] == 1
    assert report["ai"] == GOOD_ANSWER
    assert report["text"] == (
        "A steady November\n\n"
        "- You completed 3 tasks.\n- You missed 1 task.\n- Your best day was Tuesday.\n\n"
        "Tips:\n- Plan tomorrow tonight.\n- Start with the smallest task.\n- Keep your streak going."
    )

    add_events(client, "user-a", ("task_completed", baku(11, 7)))
    fake_ai.answer = {**GOOD_ANSWER, "headline": "An even better November"}
    second = client.post(f"{URL}/generate?month=2026-11", headers=auth("a"))
    assert second.status_code == 200
    assert second.json()["message"] == "Report for 2026-11 regenerated."
    replaced = second.json()["data"]
    assert replaced["stats"]["tasksCompleted"] == 4
    assert replaced["ai"]["headline"] == "An even better November"
    assert replaced["text"].startswith("An even better November")
    assert replaced["createdAt"] == report["createdAt"]
    assert replaced["updatedAt"] >= report["updatedAt"]
    assert len(all_reports(client)) == 1


def test_default_month_is_last_month(client, fake_ai):
    november_activity(client)
    response = client.post(f"{URL}/generate", headers=auth("a"))
    assert response.status_code == 201
    assert response.json()["data"]["month"] == "2026-11"


def test_current_month_is_allowed(client, fake_ai):
    assert client.post(f"{URL}/generate?month=2026-12", headers=auth("a")).status_code == 201


def test_month_without_events_still_gets_a_report(client, fake_ai):
    report = client.post(f"{URL}/generate?month=2026-11", headers=auth("b")).json()["data"]
    assert report["stats"]["tasksCompleted"] == 0
    assert report["stats"]["completionRate"] is None


# --- The AI ------------------------------------------------------------------

def test_ai_receives_only_the_stats(client, fake_ai):
    november_activity(client)
    report = client.post(f"{URL}/generate?month=2026-11", headers=auth("a")).json()["data"]
    [call] = fake_ai.calls
    assert call["system"] == reports.SYSTEM_PROMPT
    assert call["max_tokens"] == 3000
    assert json.loads(call["user"]) == report["stats"]
    # Nothing from the lists: no titles, task texts or notes.
    for text in ("Books to read", "Daily habits", "Go to the gym", "item_1", "notes"):
        assert text not in call["user"]


def test_ai_failure_still_returns_the_stats(client, fake_ai):
    november_activity(client)
    fake_ai.answer = ai.AiError("No answer within 20 seconds")
    response = client.post(f"{URL}/generate?month=2026-11", headers=auth("a"))
    assert response.status_code == 201
    body = response.json()
    assert "AI summary isn't available" in body["message"]
    assert body["data"]["ai"] is None
    assert body["data"]["text"] == ""
    assert body["data"]["stats"]["tasksCompleted"] == 3
    assert metrics.count("ai_failure", minutes=5) == 0  # the real ask_json records this one itself


@pytest.mark.parametrize("answer", [
    {**GOOD_ANSWER, "observations": ["Only one."]},
    {**GOOD_ANSWER, "tips": ["One", "", "  "]},
    {**GOOD_ANSWER, "tips": "Plan ahead."},
    {**GOOD_ANSWER, "observations": ["One", 2, "Three"]},
    {**GOOD_ANSWER, "headline": ""},
    {**GOOD_ANSWER, "headline": 42},
    {key: value for key, value in GOOD_ANSWER.items() if key != "comparison"},
    {"summary": "Something else entirely"},
])
def test_bad_ai_shape_gives_ai_null_and_records_a_failure(client, fake_ai, answer):
    fake_ai.answer = answer
    report = client.post(f"{URL}/generate?month=2026-11", headers=auth("a")).json()["data"]
    assert report["ai"] is None
    assert report["text"] == ""
    assert "stats" in report
    assert metrics.count("ai_failure", minutes=5) == 1
    assert metrics.count("ai_unusable", minutes=5) == 1  # so monitoring counts this call once


def test_long_ai_strings_are_cut(client, fake_ai):
    fake_ai.answer = {**GOOD_ANSWER, "headline": "H" * 200, "comparison": "C" * 1000,
                      "observations": ["  One  ", "Two", "Three", "Four"], "tips": ["T" * 500, "b", "c"]}
    report_ai = client.post(f"{URL}/generate?month=2026-11", headers=auth("a")).json()["data"]["ai"]
    assert report_ai["headline"] == "H" * 80
    assert report_ai["comparison"] == "C" * reports.SENTENCE_MAX
    assert report_ai["observations"] == ["One", "Two", "Three"]
    assert report_ai["tips"][0] == "T" * reports.SENTENCE_MAX


# --- Month checks ------------------------------------------------------------

@pytest.mark.parametrize("month", ["2026-13", "2026-1", "26-11", "abc", "2026-00", "2026/11"])
def test_bad_month_is_400(client, fake_ai, month):
    for response in (client.post(f"{URL}/generate", params={"month": month}, headers=auth("a")),
                     client.get(f"{URL}/{month}", headers=auth("a"))):
        if response.status_code == 404 and response.json()["error"]["code"] == "ROUTE_NOT_FOUND":
            continue  # "2026/11" is a different path for GET
        assert response.status_code == 400
        assert response.json()["error"]["details"] == [{"field": "month", "message": "month must look like 2026-11."}]
    assert fake_ai.calls == []


@pytest.mark.parametrize("month", ["2027-01", "2030-06"])
def test_future_month_is_400(client, fake_ai, month):
    response = client.post(f"{URL}/generate?month={month}", headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "month", "message": "month cannot be in the future."}]
    assert fake_ai.calls == []
    assert all_reports(client) == []


def test_sign_in_needed(client, fake_ai):
    assert client.post(f"{URL}/generate").status_code == 401
    assert client.get(URL).status_code == 401
    assert client.get(f"{URL}/2026-11").status_code == 401


# --- Reading reports ---------------------------------------------------------

def test_get_own_report(client, fake_ai):
    created = client.post(f"{URL}/generate?month=2026-11", headers=auth("a")).json()["data"]
    response = client.get(f"{URL}/2026-11", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == created


def test_another_users_report_is_404(client, fake_ai):
    client.post(f"{URL}/generate?month=2026-11", headers=auth("a"))
    for who in ("b", "admin"):
        response = client.get(f"{URL}/2026-11", headers=auth(who))
        assert response.status_code == 404
        assert response.json()["error"] == {"code": "REPORT_NOT_FOUND", "message": "You have no report for 2026-11."}
        assert client.get(URL, headers=auth(who)).json()["data"] == []


def test_list_reports_newest_first(client, fake_ai):
    client.post(f"{URL}/generate?month=2026-10", headers=auth("a"))
    fake_ai.answer = ai.AiError("down")
    client.post(f"{URL}/generate?month=2026-11", headers=auth("a"))
    client.post(f"{URL}/generate?month=2026-09", headers=auth("b"))  # someone else's

    response = client.get(URL, headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["message"] == "Found 2 reports."
    found = response.json()["data"]
    assert [entry["month"] for entry in found] == ["2026-11", "2026-10"]
    assert [entry["headline"] for entry in found] == [None, "A steady November"]  # no AI: no headline
    assert all(set(entry) == {"month", "headline", "createdAt"} for entry in found)


# --- The monthly job ---------------------------------------------------------

def test_generate_all_reports_skips_users_without_events(client, fake_ai):
    november_activity(client, "user-a")
    add_events(client, "user-b", ("task_completed", baku(10, 15)))  # October only

    result = client.portal.call(reports.generate_all_reports, baku(12, 1, 9))
    assert result == {"generated": 1, "failed": 0}
    [report] = all_reports(client)
    assert (report.userId, report.month) == ("user-a", "2026-11")


def test_generate_all_reports_keeps_going_after_a_failure(client, fake_ai, monkeypatch):
    november_activity(client, "user-a")
    november_activity(client, "user-b")
    real_compute = reports.compute_stats

    async def broken_for_user_a(user_id, month):
        if user_id == "user-a":
            raise RuntimeError("database hiccup")
        return await real_compute(user_id, month)

    monkeypatch.setattr(reports, "compute_stats", broken_for_user_a)
    result = client.portal.call(reports.generate_all_reports, baku(12, 1, 9))
    assert result == {"generated": 1, "failed": 1}
    assert [report.userId for report in all_reports(client)] == ["user-b"]


def test_generate_all_reports_uses_the_baku_month(client, fake_ai):
    # 1 January 2027 at 01:00 in Baku is still 31 December in UTC: last month is December.
    add_events(client, "user-a", ("task_completed", baku(12, 20)))
    client.portal.call(reports.generate_all_reports, baku(1, 1, 1, year=2027))
    assert [report.month for report in all_reports(client)] == ["2026-12"]


def test_monthly_job_is_scheduled():
    job = scheduler.get_job("monthly_reports")
    assert job.func is reports.generate_all_reports
    fields = {field.name: str(field) for field in job.trigger.fields}
    assert (fields["day"], fields["hour"], fields["minute"]) == ("1", "9", "0")
    assert job.misfire_grace_time == 3600
    assert str(job.trigger.timezone) == "Asia/Baku"


# --- python -m app.seed --copy-activity-to EMAIL ------------------------------

def add_google_user(client, email="me@gmail.com") -> str:
    async def save():
        user = User(name="Me", email=email, googleSub="google-123")
        await user.insert()
        return user.id
    return client.portal.call(save)


def events_of(client, user_id) -> list[ActivityEvent]:
    async def find():
        return await ActivityEvent.find({"userId": user_id}).sort("+createdAt").to_list()
    return client.portal.call(find)


def test_copy_activity_copies_the_demo_events(client):
    client.portal.call(seed.seed_database, date(2026, 12, 1))
    me = add_google_user(client)
    demo = events_of(client, "user-a")

    copied = client.portal.call(seed.copy_activity, "me@gmail.com")
    assert copied == len(demo) > 0
    mine = events_of(client, me)
    assert [(e.type, e.createdAt, e.itemId, e.data) for e in mine] == \
           [(e.type, e.createdAt, e.itemId, e.data) for e in demo]
    assert not {e.id for e in mine} & {e.id for e in demo}  # new document IDs
    assert len(events_of(client, "user-a")) == len(demo)   # the demo user keeps theirs
    assert len(events_of(client, "user-b")) > 0             # nothing was emptied


def test_copy_activity_unknown_email(client):
    client.portal.call(seed.seed_database, date(2026, 12, 1))
    with pytest.raises(seed.CopyFailed, match="no user with the email"):
        client.portal.call(seed.copy_activity, "nobody@gmail.com")


def test_copy_activity_without_demo_events(client):
    add_google_user(client)
    with pytest.raises(seed.CopyFailed, match="python -m app.seed"):
        client.portal.call(seed.copy_activity, "me@gmail.com")


def test_copy_activity_refuses_other_databases(monkeypatch):
    monkeypatch.setattr(settings, "MONGODB_DB", "production")
    with pytest.raises(seed.SeedRefused):
        asyncio.run(seed.main(copy_activity_to="me@gmail.com"))
    assert db.client is None  # it never connected


def test_copy_activity_main_empties_nothing(monkeypatch, capsys):
    from mongomock_motor import AsyncMongoMockClient

    monkeypatch.setattr(settings, "MONGODB_DB", "listmates_test")
    existing = AsyncMongoMockClient(tz_aware=True)
    database = existing["listmates_test"]

    async def prepare():
        await database["users"].insert_one({"_id": "user_me", "name": "Me", "email": "me@gmail.com"})
        await database["lists"].insert_one({"_id": "list_500", "ownerId": "user_me", "title": "Mine"})
        await database["activity_events"].insert_many([
            {"userId": "user-a", "type": "task_completed", "itemId": "item_1", "data": {},
             "createdAt": datetime(2026, 11, 3, 8, 0)},
            {"userId": "user-a", "type": "game_played", "itemId": None, "data": {"solved": True},
             "createdAt": datetime(2026, 11, 4, 8, 0)},
        ])
    asyncio.run(prepare())

    monkeypatch.setattr(db, "_make_client", lambda: existing)
    monkeypatch.setattr(existing, "close", lambda: None)  # keep it open to look at it afterwards
    asyncio.run(seed.main(copy_activity_to="me@gmail.com"))
    assert 'Copied 2 activity events from user-a to me@gmail.com in database "listmates_test"' in capsys.readouterr().out

    async def look():
        return (await database["users"].count_documents({}), await database["lists"].count_documents({}),
                await database["activity_events"].count_documents({"userId": "user-a"}),
                await database["activity_events"].count_documents({"userId": "user_me"}))
    assert asyncio.run(look()) == (1, 1, 2, 2)


def test_parse_args():
    assert seed.parse_args([]).copy_activity_to is None
    assert seed.parse_args(["--copy-activity-to", "me@gmail.com"]).copy_activity_to == "me@gmail.com"
