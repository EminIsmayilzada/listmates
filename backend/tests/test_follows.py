"""Follow requests, followers and the friends feed (issue #7)."""
from datetime import datetime, timezone

from app.models import Follow, Notification, TodoList, User
from tests.conftest import auth

USERS = "/api/v1/users"


def follow(client, follower, following, status="accepted"):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status=status).insert())


def follows(client):
    found = client.portal.call(lambda: Follow.find_all().to_list())
    return {(f.followerId, f.followingId): f.status for f in found}


def notifications(client, type):
    return client.portal.call(lambda: Notification.find({"type": type}).to_list())


def add_user(client, user_id, name):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test").insert())


# --- POST /users/{id}/follow ----------------------------------------------------------

def test_follow_makes_a_pending_request_and_notifies(client):
    response = client.post(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.status_code == 201
    assert response.json()["data"] == {"userId": "user-b", "followStatus": "pending"}
    assert follows(client) == {("user-a", "user-b"): "pending"}
    [note] = notifications(client, "follow_request")
    assert (note.userId, note.actorId, note.text) == ("user-b", "user-a", "Aysel Mammadova wants to follow you.")


def test_follow_twice_is_409(client):
    client.post(f"{USERS}/user-b/follow", headers=auth("a"))
    response = client.post(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "FOLLOW_ALREADY_EXISTS"
    assert len(notifications(client, "follow_request")) == 1


def test_follow_someone_you_follow_is_409(client):
    follow(client, "user-a", "user-b")
    response = client.post(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "You already follow this user."


def test_follow_yourself_is_409(client):
    response = client.post(f"{USERS}/user-a/follow", headers=auth("a"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CANNOT_FOLLOW_YOURSELF"


def test_follow_unknown_user_is_404(client):
    assert client.post(f"{USERS}/nobody/follow", headers=auth("a")).status_code == 404


def test_follow_needs_sign_in(client):
    assert client.post(f"{USERS}/user-b/follow").status_code == 401


# --- DELETE /users/{id}/follow ---------------------------------------------------------

def test_cancel_request(client):
    follow(client, "user-a", "user-b", status="pending")
    response = client.delete(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["message"] == "Follow request cancelled."
    assert follows(client) == {}


def test_unfollow(client):
    follow(client, "user-a", "user-b")
    follow(client, "user-b", "user-a")
    response = client.delete(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.json()["message"] == "Unfollowed."
    assert follows(client) == {("user-b", "user-a"): "accepted"}


def test_unfollow_without_follow_is_404(client):
    response = client.delete(f"{USERS}/user-b/follow", headers=auth("a"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FOLLOW_NOT_FOUND"


# --- /me/follow-requests ------------------------------------------------------------------

def test_list_requests_waiting_for_me(client):
    add_user(client, "user-c", "Kamran Aliyev")
    follow(client, "user-a", "user-b", status="pending")
    follow(client, "user-c", "user-b", status="pending")
    follow(client, "admin", "user-b")  # accepted: not a request
    follow(client, "user-b", "user-a", status="pending")  # mine to someone else
    response = client.get("/api/v1/me/follow-requests", headers=auth("b"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert {person["id"] for person in data} == {"user-a", "user-c"}
    assert set(data[0]) == {"id", "name", "avatarUrl", "since"}


def test_accept_request_notifies_the_follower(client):
    follow(client, "user-a", "user-b", status="pending")
    response = client.post("/api/v1/me/follow-requests/user-a/accept", headers=auth("b"))
    assert response.status_code == 200
    assert follows(client) == {("user-a", "user-b"): "accepted"}
    [note] = notifications(client, "follow_accepted")
    assert (note.userId, note.actorId) == ("user-a", "user-b")
    assert client.get(f"{USERS}/user-b", headers=auth("a")).json()["data"]["followStatus"] == "following"


def test_accept_twice_is_404(client):
    follow(client, "user-a", "user-b", status="pending")
    client.post("/api/v1/me/follow-requests/user-a/accept", headers=auth("b"))
    response = client.post("/api/v1/me/follow-requests/user-a/accept", headers=auth("b"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FOLLOW_REQUEST_NOT_FOUND"


def test_cannot_accept_your_own_request(client):
    follow(client, "user-a", "user-b", status="pending")
    assert client.post("/api/v1/me/follow-requests/user-b/accept", headers=auth("a")).status_code == 404
    assert follows(client) == {("user-a", "user-b"): "pending"}


def test_decline_request_deletes_it(client):
    follow(client, "user-a", "user-b", status="pending")
    response = client.post("/api/v1/me/follow-requests/user-a/decline", headers=auth("b"))
    assert response.status_code == 200
    assert follows(client) == {}
    assert notifications(client, "follow_accepted") == []
    # They may ask again.
    assert client.post(f"{USERS}/user-b/follow", headers=auth("a")).status_code == 201


def test_decline_without_request_is_404(client):
    assert client.post("/api/v1/me/follow-requests/user-a/decline", headers=auth("b")).status_code == 404


def test_request_bad_id_is_400(client):
    assert client.post("/api/v1/me/follow-requests/bad!id/accept", headers=auth("b")).status_code == 400


# --- followers and following ------------------------------------------------------------------

def test_followers_and_following_are_accepted_only(client):
    follow(client, "user-a", "user-b")
    follow(client, "admin", "user-b", status="pending")
    followers = client.get(f"{USERS}/user-b/followers", headers=auth("a")).json()["data"]
    assert [p["id"] for p in followers] == ["user-a"]
    following = client.get(f"{USERS}/user-a/following", headers=auth("b")).json()["data"]
    assert [p["id"] for p in following] == ["user-b"]
    assert "email" not in following[0]
    assert client.get(f"{USERS}/admin/following", headers=auth("a")).json()["data"] == []


def test_followers_unknown_user_is_404(client):
    assert client.get(f"{USERS}/nobody/followers", headers=auth("a")).status_code == 404


# --- GET /feed -------------------------------------------------------------------------------

def touch(client, list_id, when):
    async def save():
        await TodoList.get_motor_collection().update_one({"_id": list_id}, {"$set": {"updatedAt": when}})
    client.portal.call(save)


def test_feed_shows_public_and_network_lists_of_people_i_follow(client):
    follow(client, "user-a", "user-b")
    response = client.get("/api/v1/feed", headers=auth("a"))
    assert response.status_code == 200
    body = response.json()
    # list_203 is Personal: never in the feed. Newest updatedAt first.
    assert [lst["id"] for lst in body["data"]] == ["list_202", "list_201"]
    assert body["data"][0]["owner"] == {"id": "user-b", "name": "Leyla Hasanova", "avatarUrl": None}
    assert body["meta"] == {"total": 2, "page": 1, "perPage": 10}


def test_feed_orders_by_last_update(client):
    follow(client, "user-a", "user-b")
    touch(client, "list_201", datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert [lst["id"] for lst in client.get("/api/v1/feed", headers=auth("a")).json()["data"]] == [
        "list_201", "list_202"]


def test_feed_ignores_pending_follows_and_my_own_lists(client):
    follow(client, "user-a", "user-b", status="pending")
    body = client.get("/api/v1/feed", headers=auth("a")).json()
    assert body["data"] == []
    assert body["meta"]["total"] == 0


def test_feed_pages(client):
    follow(client, "user-b", "user-a")
    body = client.get("/api/v1/feed", params={"page": "2", "perPage": "2"}, headers=auth("b")).json()
    assert body["meta"]["total"] == 5  # 4 Public + 1 Network of user-a
    assert len(body["data"]) == 2


def test_feed_bad_page_is_400(client):
    assert client.get("/api/v1/feed", params={"page": "0"}, headers=auth("a")).status_code == 400


def test_feed_needs_sign_in(client):
    assert client.get("/api/v1/feed").status_code == 401
