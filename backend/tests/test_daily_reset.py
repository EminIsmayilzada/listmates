"""The nightly job: reset_daily_tasks() and its place in the scheduler."""
from datetime import datetime, timedelta, timezone

from conftest import auth

from app.models import ActivityEvent, TodoList
from app.scheduler import TIMEZONE, reset_daily_tasks, scheduler

MIDNIGHT = datetime(2026, 12, 1, 0, 0, tzinfo=TIMEZONE)
# list_102 (user-a) has two daily items, both not done: item_4 and item_5.


def reset(client, now=MIDNIGHT):
    client.portal.call(reset_daily_tasks, now)


def load(client, list_id="list_102") -> TodoList:
    async def get():
        return await TodoList.get(list_id)
    return client.portal.call(get)


def states(client, list_id="list_102") -> dict:
    """{item id: (done, missedOn)}"""
    return {item.id: (item.done, item.missedOn) for item in load(client, list_id).items}


def missed_events(client) -> list[ActivityEvent]:
    async def get():
        return await ActivityEvent.find({"type": "task_missed"}).sort("+createdAt", "+_id").to_list()
    return client.portal.call(get)


def set_done(client, done_id):
    doc = load(client)
    body = {"title": doc.title, "visibility": doc.visibility,
            "items": [{"id": item.id, "text": item.text, "repeatDaily": True, "done": item.id == done_id}
                      for item in doc.items]}
    assert client.put("/api/v1/lists/list_102", json=body, headers=auth("a")).status_code == 200


def test_missed_items_are_recorded_and_logged(client):
    reset(client)
    assert states(client) == {"item_4": (False, ["2026-11-30"]), "item_5": (False, ["2026-11-30"])}
    assert [(e.userId, e.listId, e.itemId) for e in missed_events(client)] == [
        ("user-a", "list_102", "item_4"), ("user-a", "list_102", "item_5")]


def test_event_is_dated_on_the_missed_day(client):
    reset(client)
    created = missed_events(client)[0].createdAt.replace(tzinfo=timezone.utc)  # stored in UTC
    assert created == datetime(2026, 11, 30, 23, 59, tzinfo=TIMEZONE)


def test_done_items_are_reset_and_not_missed(client):
    set_done(client, "item_4")
    reset(client)
    assert states(client) == {"item_4": (False, []), "item_5": (False, ["2026-11-30"])}
    assert [e.itemId for e in missed_events(client)] == ["item_5"]


def test_items_that_do_not_repeat_are_untouched(client):
    body = {"title": "Mixed", "items": [{"text": "Daily", "done": True, "repeatDaily": True},
                                        {"text": "Done once", "done": True}, {"text": "Open once"}]}
    list_id = client.post("/api/v1/lists", json=body, headers=auth("b")).json()["data"]["id"]
    reset(client)
    assert list(states(client, list_id).values()) == [(False, []), (True, []), (False, [])]
    assert all(e.listId != list_id for e in missed_events(client))


def test_each_missed_day_is_added(client):
    reset(client)
    set_done(client, "item_4")
    reset(client, MIDNIGHT + timedelta(days=1))
    reset(client, MIDNIGHT + timedelta(days=2))
    assert states(client) == {"item_4": (False, ["2026-11-30", "2026-12-02"]),
                              "item_5": (False, ["2026-11-30", "2026-12-01", "2026-12-02"])}


def test_same_missed_day_is_not_recorded_twice(client):
    reset(client)
    reset(client)
    assert states(client)["item_4"] == (False, ["2026-11-30"])
    assert len(missed_events(client)) == 2


def test_yesterday_is_counted_in_baku_time(client):
    reset(client, datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc))  # 00:00 on 1 December in Baku
    assert states(client)["item_4"][1] == ["2026-11-30"]


def test_now_defaults_to_the_current_time(client):
    before = datetime.now(TIMEZONE).date()
    client.portal.call(reset_daily_tasks)
    after = datetime.now(TIMEZONE).date()
    expected = {(day - timedelta(days=1)).isoformat() for day in (before, after)}
    assert states(client)["item_4"][1][0] in expected


def test_updated_at_stays_the_same(client):
    before = load(client).updatedAt
    reset(client)
    assert load(client).updatedAt == before


def test_job_runs_at_midnight_in_baku():
    trigger = scheduler.get_job("reset_daily_tasks").trigger
    noon = datetime(2026, 11, 30, 12, 0, tzinfo=TIMEZONE)
    assert trigger.get_next_fire_time(None, noon) == MIDNIGHT


# --- missedOn in the API (read-only) ------------------------------------------

def api_items(client, list_id="list_102", who="a") -> dict:
    data = client.get(f"/api/v1/lists/{list_id}", headers=auth(who)).json()["data"]
    return {item["id"]: item for item in data["items"]}


def test_api_shows_missed_days(client):
    assert api_items(client)["item_4"]["missedOn"] == []
    reset(client)
    assert api_items(client)["item_4"]["missedOn"] == ["2026-11-30"]
    # Other people who can see the list see them too (needed for nudges).
    assert api_items(client, who="admin")["item_5"]["missedOn"] == ["2026-11-30"]


def test_missed_days_cannot_be_changed_by_the_client(client):
    reset(client)
    items = list(api_items(client).values())
    items[0]["missedOn"] = []  # try to hide the missed day
    items[1]["missedOn"] = ["2020-01-01", "not a date"]
    items.append({"text": "New daily", "repeatDaily": True, "missedOn": ["2026-11-29"]})
    body = {"title": "Daily habits", "visibility": "network", "items": items}
    response = client.put("/api/v1/lists/list_102", json=body, headers=auth("a"))
    assert response.status_code == 200
    saved = response.json()["data"]["items"]
    assert [item["missedOn"] for item in saved] == [["2026-11-30"], ["2026-11-30"], []]
    assert states(client) == {"item_4": (False, ["2026-11-30"]), "item_5": (False, ["2026-11-30"]),
                              saved[2]["id"]: (False, [])}


def test_new_items_have_no_missed_days(client):
    body = {"title": "Habits", "items": [{"text": "Read", "repeatDaily": True, "missedOn": ["2026-11-29"]}]}
    response = client.post("/api/v1/lists", json=body, headers=auth("a"))
    assert response.status_code == 201
    assert response.json()["data"]["items"][0]["missedOn"] == []
