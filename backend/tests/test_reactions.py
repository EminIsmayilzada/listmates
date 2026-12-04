"""Emoji reactions on lists and tasks (issue #9)."""
from urllib.parse import quote

import pytest

from app.models import Follow, Notification, Reaction
from tests.conftest import auth

THUMBS, HEART, FIRE, CLAP, LAUGH, MUSCLE = "\U0001F44D", "❤️", "\U0001F525", "\U0001F44F", "\U0001F602", "\U0001F4AA"


def url(emoji, list_id="list_101"):
    return f"/api/v1/lists/{list_id}/reactions/{quote(emoji)}"


def put(client, emoji=FIRE, who="b", list_id="list_101", item_id=None):
    params = {"itemId": item_id} if item_id else {}
    return client.put(url(emoji, list_id), params=params, headers=auth(who))


def delete(client, emoji=FIRE, who="b", list_id="list_101", item_id=None):
    params = {"itemId": item_id} if item_id else {}
    return client.delete(url(emoji, list_id), params=params, headers=auth(who))


def summary(client, who="b", list_id="list_101"):
    response = client.get(f"/api/v1/lists/{list_id}/reactions", headers=auth(who))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def stored(client):
    return client.portal.call(lambda: Reaction.find_all().to_list())


def reaction_notes(client):
    return client.portal.call(lambda: Notification.find({"type": "reaction"}).to_list())


@pytest.mark.parametrize("emoji", [THUMBS, HEART, FIRE, CLAP, LAUGH, MUSCLE])
def test_each_emoji_can_be_added(client, emoji):
    response = put(client, emoji)
    assert response.status_code == 200
    assert response.json()["data"] == {"emoji": emoji, "itemId": None, "count": 1, "reacted": True}


def test_add_notifies_owner_once(client):
    put(client)
    response = put(client)
    assert response.status_code == 200
    assert response.json()["message"] == "You had already added this reaction."
    assert response.json()["data"]["count"] == 1
    assert len(stored(client)) == 1
    [note] = reaction_notes(client)
    assert (note.userId, note.actorId, note.listId) == ("user-a", "user-b", "list_101")
    assert note.text == f"Leyla Hasanova reacted {FIRE} to 'Books to read'."


def test_owner_reacting_to_own_list_is_not_notified(client):
    put(client, who="a")
    assert reaction_notes(client) == []


def test_react_to_an_item(client):
    response = put(client, item_id="item_2")
    assert response.json()["data"] == {"emoji": FIRE, "itemId": "item_2", "count": 1, "reacted": True}
    [note] = reaction_notes(client)
    assert note.itemId == "item_2"
    assert note.text == f"Leyla Hasanova reacted {FIRE} to 'Deep Work' in 'Books to read'."


def test_list_and_item_reactions_are_separate(client):
    put(client)
    put(client, item_id="item_2")
    assert len(stored(client)) == 2


def test_heart_without_variation_selector_is_the_heart(client):
    response = put(client, "❤")
    assert response.json()["data"]["emoji"] == HEART


def test_summary_counts_and_my_reactions(client):
    put(client, FIRE, who="b")
    put(client, FIRE, who="a")
    put(client, THUMBS, who="a")
    put(client, CLAP, who="b", item_id="item_2")
    assert summary(client, who="b") == {
        "list": [{"emoji": THUMBS, "count": 1, "reacted": False}, {"emoji": FIRE, "count": 2, "reacted": True}],
        "items": {"item_2": [{"emoji": CLAP, "count": 1, "reacted": True}]},
    }


def test_summary_empty(client):
    assert summary(client) == {"list": [], "items": {}}


def test_remove(client):
    put(client)
    response = delete(client)
    assert response.status_code == 200
    assert response.json()["data"] == {"emoji": FIRE, "itemId": None, "count": 0, "reacted": False}
    assert stored(client) == []


def test_remove_only_my_reaction(client):
    put(client, who="a")
    response = delete(client, who="b")
    assert response.json()["message"] == "You had not added this reaction."
    assert response.json()["data"]["count"] == 1


def test_invalid_emoji_is_400(client):
    response = put(client, "x")
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "emoji"


def test_bad_item_id_is_400(client):
    assert put(client, item_id="nope").status_code == 400


def test_missing_item_is_404(client):
    assert put(client, item_id="item_999").status_code == 404


def test_network_list_needs_accepted_follow(client):
    assert put(client, list_id="list_102").status_code == 404
    assert client.get("/api/v1/lists/list_102/reactions", headers=auth("b")).status_code == 404
    client.portal.call(lambda: Follow(followerId="user-b", followingId="user-a", status="accepted").insert())
    assert put(client, list_id="list_102").status_code == 200


def test_personal_list(client):
    assert put(client, list_id="list_103").status_code == 404
    assert put(client, who="admin", list_id="list_103").status_code == 403


def test_reactions_need_sign_in(client):
    assert client.put(url(FIRE)).status_code == 401
    assert client.get("/api/v1/lists/list_101/reactions").status_code == 401
