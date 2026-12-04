"""Comments on lists (issue #8)."""
import pytest

from app.models import Comment, Follow, Notification
from tests.conftest import auth


def url(list_id="list_101"):
    return f"/api/v1/lists/{list_id}/comments"


def post(client, text="Nice list!", who="b", list_id="list_101", **extra):
    return client.post(url(list_id), json={"text": text, **extra}, headers=auth(who))


def follow(client, follower, following):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status="accepted").insert())


def comment_notes(client):
    return client.portal.call(lambda: Notification.find({"type": "comment"}).to_list())


def test_comment_on_public_list_notifies_owner(client):
    response = post(client, "  Great picks!  ")
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["text"] == "Great picks!"
    assert data["author"] == {"id": "user-b", "name": "Leyla Hasanova", "avatarUrl": None}
    assert data["listId"] == "list_101" and data["itemId"] is None
    [note] = comment_notes(client)
    assert (note.userId, note.actorId, note.listId) == ("user-a", "user-b", "list_101")
    assert note.text == "Leyla Hasanova commented on 'Books to read'."


def test_own_comment_does_not_notify(client):
    assert post(client, who="a").status_code == 201
    assert comment_notes(client) == []


def test_comment_on_an_item(client):
    response = post(client, itemId="item_2")
    assert response.json()["data"]["itemId"] == "item_2"
    assert comment_notes(client)[0].itemId == "item_2"


def test_comment_on_missing_item_is_404(client):
    response = post(client, itemId="item_999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ITEM_NOT_FOUND"


def test_list_comments_oldest_first(client):
    first = post(client, "First").json()["data"]["id"]
    second = post(client, "Second", who="a").json()["data"]["id"]
    response = client.get(url(), headers=auth("b"))
    assert response.status_code == 200
    assert [c["id"] for c in response.json()["data"]] == [first, second]


def test_network_list_needs_accepted_follow(client):
    assert post(client, list_id="list_102").status_code == 404
    assert client.get(url("list_102"), headers=auth("b")).status_code == 404
    follow(client, "user-b", "user-a")
    assert post(client, list_id="list_102").status_code == 201


def test_someone_elses_personal_list_is_404(client):
    response = post(client, list_id="list_103")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "LIST_NOT_FOUND"


def test_admin_cannot_comment_on_personal_list(client):
    assert post(client, who="admin", list_id="list_103").status_code == 403


def test_owner_can_comment_on_own_personal_list(client):
    assert post(client, who="a", list_id="list_103").status_code == 201


@pytest.mark.parametrize("body, field", [
    ({"text": ""}, "text"), ({"text": "   "}, "text"), ({"text": "x" * 501}, "text"), ({}, "text"),
    ({"text": "ok", "itemId": "bad"}, "itemId"), ({"text": "ok", "extra": 1}, "extra"),
])
def test_invalid_comment_is_400(client, body, field):
    response = client.post(url(), json=body, headers=auth("b"))
    assert response.status_code == 400
    assert field in [d["field"] for d in response.json()["error"]["details"]]


def test_500_characters_is_fine(client):
    assert post(client, "x" * 500).status_code == 201


def test_bad_list_id_is_400(client):
    assert client.get(url("nope"), headers=auth("b")).status_code == 400


def test_comments_need_sign_in(client):
    assert client.get(url()).status_code == 401
    assert client.post(url(), json={"text": "hi"}).status_code == 401


# --- DELETE ---------------------------------------------------------------------------

def stored_comments(client):
    return client.portal.call(lambda: Comment.find_all().to_list())


def test_author_can_delete(client):
    comment_id = post(client).json()["data"]["id"]
    response = client.delete(f"{url()}/{comment_id}", headers=auth("b"))
    assert response.status_code == 200
    assert stored_comments(client) == []


def test_list_owner_can_delete(client):
    comment_id = post(client).json()["data"]["id"]
    assert client.delete(f"{url()}/{comment_id}", headers=auth("a")).status_code == 200


def test_others_cannot_delete(client):
    comment_id = post(client, who="a").json()["data"]["id"]
    response = client.delete(f"{url()}/{comment_id}", headers=auth("b"))
    assert response.status_code == 403
    assert len(stored_comments(client)) == 1


def test_delete_comment_of_another_list_is_404(client):
    comment_id = post(client).json()["data"]["id"]
    response = client.delete(f"{url('list_104')}/{comment_id}", headers=auth("b"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COMMENT_NOT_FOUND"


def test_delete_bad_comment_id_is_400(client):
    assert client.delete(f"{url()}/xyz", headers=auth("b")).status_code == 400


def test_deleting_the_list_deletes_its_comments(client):
    post(client)
    assert client.delete("/api/v1/lists/list_101", headers=auth("a")).status_code == 200
    assert stored_comments(client) == []
