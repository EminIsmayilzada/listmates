"""Nudges about missed daily tasks (issue #10)."""
from datetime import date

import pytest

from app import dates
from app.models import ActivityEvent, Follow, Notification, Nudge, TodoList
from tests.conftest import auth

TODAY = date(2026, 12, 1)
# list_102 (user-a, Network): item_4 "Go to the gym" and item_5 "Read 20 pages", both daily.


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(dates, "today_in_baku", lambda: TODAY)


def follow(client, follower="user-b", following="user-a", status="accepted"):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status=status).insert())


def set_missed(client, item_id, days, list_id="list_102"):
    async def save():
        await TodoList.get_motor_collection().update_one(
            {"_id": list_id, "items.id": item_id}, {"$set": {"items.$.missedOn": days}})
    client.portal.call(save)


def nudge(client, item_id="item_4", who="b", list_id="list_102", **body):
    return client.post(f"/api/v1/lists/{list_id}/items/{item_id}/nudge", headers=auth(who),
                       **({"json": body} if body else {}))


def find(client, model, **query):
    return client.portal.call(lambda: model.find(query).to_list())


def test_nudge_missed_yesterday(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = nudge(client)
    assert response.status_code == 201
    assert response.json()["data"] == {"listId": "list_102", "itemId": "item_4", "toId": "user-a",
                                       "emoji": None, "canNudge": False}
    [saved] = find(client, Nudge)
    assert (saved.fromId, saved.toId, saved.day, saved.emoji) == ("user-b", "user-a", "2026-12-01", None)
    [note] = find(client, Notification, type="nudge")
    assert (note.userId, note.actorId, note.listId, note.itemId) == ("user-a", "user-b", "list_102", "item_4")
    assert note.text == "Leyla nudged you about 'Go to the gym'"
    [event] = find(client, ActivityEvent, type="nudge_received")
    assert (event.userId, event.actorId, event.itemId) == ("user-a", "user-b", "item_4")


def test_nudge_missed_today(client):
    follow(client)
    set_missed(client, "item_4", ["2026-12-01"])
    assert nudge(client).status_code == 201


def test_nudge_twice_a_day_is_409(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    nudge(client)
    response = nudge(client)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NUDGE_ALREADY_SENT"
    assert len(find(client, Notification, type="nudge")) == 1


def test_nudge_again_the_next_day(client, monkeypatch):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30", "2026-12-01"])
    nudge(client)
    monkeypatch.setattr(dates, "today_in_baku", lambda: date(2026, 12, 2))
    assert nudge(client).status_code == 201


def test_another_task_can_be_nudged_the_same_day(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    set_missed(client, "item_5", ["2026-11-30"])
    nudge(client, "item_4")
    assert nudge(client, "item_5").status_code == 201


@pytest.mark.parametrize("missed", [[], ["2026-11-29"], ["2026-11-28", "2026-11-29"]])
def test_task_not_missed_recently_is_409(client, missed):
    follow(client)
    set_missed(client, "item_4", missed)
    response = nudge(client)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TASK_NOT_MISSED"


def test_not_a_follower_of_a_public_list_is_403(client):
    set_missed(client, "item_1", ["2026-11-30"], list_id="list_101")
    response = nudge(client, "item_1", list_id="list_101")
    assert response.status_code == 403
    follow(client)
    assert nudge(client, "item_1", list_id="list_101").status_code == 201


def test_pending_follower_cannot_see_network_list(client):
    follow(client, status="pending")
    set_missed(client, "item_4", ["2026-11-30"])
    assert nudge(client).status_code == 404


def test_owner_cannot_nudge_themselves(client):
    set_missed(client, "item_4", ["2026-11-30"])
    assert nudge(client, who="a").status_code == 403


def test_missing_item_is_404(client):
    follow(client)
    assert nudge(client, "item_999").status_code == 404


def test_bad_ids_are_400(client):
    assert nudge(client, "nope").status_code == 400
    assert nudge(client, list_id="nope").status_code == 400


SKULL, HEADSTONE, POINT, SNAIL, FOG, VOMIT = "💀", "🪦", "🫵", "🐌", "😶‍🌫️", "🤮"


@pytest.mark.parametrize("emoji", [SKULL, HEADSTONE, POINT, SNAIL, FOG, VOMIT])
def test_nudge_with_an_emoji(client, emoji):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = nudge(client, emoji=emoji)
    assert response.status_code == 201, response.text
    assert response.json()["data"]["emoji"] == emoji
    [saved] = find(client, Nudge)
    assert saved.emoji == emoji
    [note] = find(client, Notification, type="nudge")
    assert note.text == f"Leyla nudged you {emoji} about 'Go to the gym'"


def test_fog_without_variation_selector_is_the_fog(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = nudge(client, emoji="😶‍🌫")
    assert response.json()["data"]["emoji"] == FOG


def test_nudge_with_null_emoji_is_plain(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = nudge(client, emoji=None)
    assert response.status_code == 201
    assert response.json()["data"]["emoji"] is None


@pytest.mark.parametrize("body, field", [({"emoji": "👍"}, "emoji"), ({"emoji": 5}, "emoji"),
                                         ({"emoji": SNAIL, "note": "hi"}, "note")])
def test_bad_nudge_body_is_400(client, body, field):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = nudge(client, **body)
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == field
    assert find(client, Nudge) == []


def test_nudge_body_must_be_a_json_object(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    response = client.post("/api/v1/lists/list_102/items/item_4/nudge", headers=auth("b"), content=b"[1]")
    assert response.status_code == 400


def test_bad_emoji_is_checked_after_role(client):
    """Not a follower: 403 comes before the body check."""
    set_missed(client, "item_1", ["2026-11-30"], list_id="list_101")
    assert nudge(client, "item_1", list_id="list_101", emoji="👍").status_code == 403


def test_bad_emoji_is_checked_before_business_rules(client):
    follow(client)
    assert nudge(client, emoji="👍").status_code == 400  # not missed (409) would come after


def test_nudge_needs_sign_in(client):
    assert client.post("/api/v1/lists/list_102/items/item_4/nudge").status_code == 401


# --- canNudge on list responses -----------------------------------------------------------

def can_nudge(client, who="b", list_id="list_102"):
    response = client.get(f"/api/v1/lists/{list_id}", headers=auth(who))
    assert response.status_code == 200
    return {item["id"]: item.get("canNudge") for item in response.json()["data"]["items"]}


def test_can_nudge_flags(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    assert can_nudge(client) == {"item_4": True, "item_5": False}
    nudge(client)
    assert can_nudge(client) == {"item_4": False, "item_5": False}


def test_can_nudge_false_for_non_followers(client):
    set_missed(client, "item_1", ["2026-11-30"], list_id="list_101")
    assert can_nudge(client, list_id="list_101")["item_1"] is False


def test_owner_view_has_no_flags(client):
    assert can_nudge(client, who="a") == {"item_4": None, "item_5": None}


def test_feed_has_flags(client):
    follow(client)
    set_missed(client, "item_4", ["2026-11-30"])
    feed = client.get("/api/v1/feed", headers=auth("b")).json()["data"]
    daily = next(lst for lst in feed if lst["id"] == "list_102")
    assert daily["items"][0]["canNudge"] is True


def test_list_from_get_can_be_sent_back_in_put(client):
    follow(client, follower="user-a", following="user-b")
    data = client.get("/api/v1/lists/list_102", headers=auth("a")).json()["data"]
    data["items"][0]["canNudge"] = True  # a read-only field is ignored
    body = {key: data[key] for key in ("title", "visibility", "items")}
    assert client.put("/api/v1/lists/list_102", json=body, headers=auth("a")).status_code == 200
