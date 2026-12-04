"""The notifications bell (issue #11): list, unread count, mark one read, mark all read."""
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from app.models import Notification, User
from app.notify import notify
from tests.conftest import auth

URL = "/api/v1/notifications"
START = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def add(client, user_id="user-a", type="comment", minutes=0, **fields):
    """Save a notification for user_id, `minutes` after START. Returns its ID."""
    async def save():
        doc = Notification(userId=user_id, type=type, createdAt=START + timedelta(minutes=minutes), **fields)
        await doc.insert()
        return str(doc.id)
    return client.portal.call(save)


def get(client, who="a", **params):
    return client.get(URL, params=params, headers=auth(who))


def stored(client, notification_id):
    return client.portal.call(Notification.get, ObjectId(notification_id))


# --- GET /notifications ----------------------------------------------------------

def test_list_is_newest_first_with_actor_and_link(client):
    old = add(client, type="follow_request", actorId="user-b", minutes=0, text="Leyla wants to follow you.")
    new = add(client, type="comment", actorId="user-b", listId="list_101", itemId="item_1001", minutes=5,
              text="Leyla commented on Books to read.")
    response = get(client)
    assert response.status_code == 200
    body = response.json()
    assert [n["id"] for n in body["data"]] == [new, old]
    assert body["meta"] == {"total": 2, "page": 1, "perPage": 20, "unread": 2}
    assert body["message"] == "Found 2 notifications."
    assert body["data"][0] == {
        "id": new, "type": "comment", "text": "Leyla commented on Books to read.", "read": False,
        "actor": {"id": "user-b", "name": "Leyla Hasanova", "avatarUrl": None},
        "listId": "list_101", "itemId": "item_1001", "groupId": None,
        "link": "/lists/list_101?item=item_1001", "createdAt": "2026-12-01T09:05:00Z",
    }
    assert body["data"][1]["link"] == "/profile?tab=requests"


def test_list_shows_only_my_notifications(client):
    mine = add(client, user_id="user-a")
    add(client, user_id="user-b")
    assert [n["id"] for n in get(client).json()["data"]] == [mine]


def test_list_is_empty_for_a_new_user(client):
    body = get(client, who="admin").json()
    assert body["data"] == []
    assert body["meta"]["total"] == 0
    assert body["meta"]["unread"] == 0


def test_list_pages(client):
    ids = [add(client, minutes=minute) for minute in range(5)]
    body = get(client, page="2", perPage="2").json()
    assert [n["id"] for n in body["data"]] == [ids[2], ids[1]]
    assert body["meta"] == {"total": 5, "page": 2, "perPage": 2, "unread": 5}
    assert get(client, page="4", perPage="2").json()["data"] == []


@pytest.mark.parametrize("params, field", [({"page": "0"}, "page"), ({"page": "x"}, "page"),
                                           ({"perPage": "51"}, "perPage"), ({"perPage": "0"}, "perPage")])
def test_list_bad_paging_is_400(client, params, field):
    response = get(client, **params)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"][0]["field"] == field


def test_system_and_deleted_actors_show_as_null(client):
    add(client, type="game_reminder", actorId=None)
    add(client, type="nudge", actorId="user-gone", minutes=1)
    actors = [n["actor"] for n in get(client).json()["data"]]
    assert actors == [None, None]


def test_actor_avatar_is_included(client):
    async def set_avatar():
        user = await User.get("user-b")
        user.avatarUrl = "https://example.com/b.png"
        await user.save()
    client.portal.call(set_avatar)
    add(client, type="reaction", actorId="user-b", listId="list_101")
    assert get(client).json()["data"][0]["actor"]["avatarUrl"] == "https://example.com/b.png"


@pytest.mark.parametrize("fields, link", [
    ({"type": "follow_request", "actorId": "user-b"}, "/profile?tab=requests"),
    ({"type": "follow_accepted", "actorId": "user-b"}, "/users/user-b"),
    ({"type": "comment", "listId": "list_101"}, "/lists/list_101"),
    ({"type": "reaction", "listId": "list_101", "itemId": "item_1002"}, "/lists/list_101?item=item_1002"),
    ({"type": "nudge", "listId": "list_101", "itemId": "item_1001"}, "/lists/list_101?item=item_1001"),
    ({"type": "nudge"}, "/tasks"),
    ({"type": "assignment", "listId": "list_301", "itemId": "item_9"}, "/lists/list_301?item=item_9"),
    ({"type": "game_reminder", "actorId": "user-b"}, "/game"),
    ({"type": "group_added", "groupId": "a" * 24}, f"/groups/{'a' * 24}"),
    ({"type": "group_added"}, "/groups"),
    ({"type": "meeting", "url": "https://meet.google.com/abc-defg-hij"}, "https://meet.google.com/abc-defg-hij"),
    ({"type": "meeting", "url": "javascript:alert(1)", "groupId": "b" * 24}, f"/groups/{'b' * 24}"),
])
def test_link_target_for_each_type(client, fields, link):
    add(client, **fields)
    assert get(client).json()["data"][0]["link"] == link


def test_notify_skips_acting_on_your_own_things(client):
    assert client.portal.call(lambda: notify("user-a", "comment", actor_id="user-a")) is None
    client.portal.call(lambda: notify("user-a", "group_added", actor_id="user-b", group_id="c" * 24))
    data = get(client).json()["data"]
    assert len(data) == 1
    assert data[0]["groupId"] == "c" * 24


# --- GET /notifications/unread-count -----------------------------------------------

def test_unread_count_counts_only_my_unread(client):
    add(client)
    add(client, read=True)
    add(client, user_id="user-b")
    response = client.get(f"{URL}/unread-count", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == {"unread": 1}


# --- POST /notifications/{id}/read -------------------------------------------------

def test_mark_one_read(client):
    first = add(client)
    second = add(client, minutes=1)
    response = client.post(f"{URL}/{first}/read", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"]["id"] == first
    assert response.json()["data"]["read"] is True
    assert stored(client, first).read is True
    assert stored(client, second).read is False
    assert client.get(f"{URL}/unread-count", headers=auth("a")).json()["data"] == {"unread": 1}


def test_mark_read_twice_is_fine(client):
    notification_id = add(client, read=True)
    response = client.post(f"{URL}/{notification_id}/read", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"]["read"] is True


def test_someone_elses_notification_is_404(client):
    theirs = add(client, user_id="user-b")
    response = client.post(f"{URL}/{theirs}/read", headers=auth("a"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"
    assert stored(client, theirs).read is False


def test_missing_notification_is_404(client):
    response = client.post(f"{URL}/{ObjectId()}/read", headers=auth("a"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"


def test_bad_notification_id_is_400(client):
    response = client.post(f"{URL}/not-an-id/read", headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# --- POST /notifications/read-all --------------------------------------------------

def test_read_all_marks_only_mine(client):
    add(client)
    add(client, minutes=1)
    add(client, read=True)
    theirs = add(client, user_id="user-b")
    response = client.post(f"{URL}/read-all", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == {"updated": 2}
    assert get(client).json()["meta"]["unread"] == 0
    assert stored(client, theirs).read is False


def test_read_all_with_nothing_unread(client):
    response = client.post(f"{URL}/read-all", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == {"updated": 0}


# --- Sign-in ------------------------------------------------------------------------

@pytest.mark.parametrize("method, path", [("get", ""), ("get", "/unread-count"), ("post", "/read-all"),
                                          ("post", "/not-an-id/read")])
def test_needs_sign_in(client, method, path):
    response = getattr(client, method)(f"{URL}{path}")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
