"""Profiles (issue #6): GET /users/{id}, GET /users/{id}/public-lists, GET /users?search=, PATCH /me."""
import pytest

from app.models import Follow, User
from tests.conftest import auth

USERS = "/api/v1/users"


def follow(client, follower, following, status="accepted"):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status=status).insert())


def add_user(client, user_id, name, **fields):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test", **fields).insert())


def patch_me(client, body, who="a"):
    return client.patch("/api/v1/me", json=body, headers=auth(who))


# --- GET /users/{id} ---------------------------------------------------------------

def test_profile_has_public_fields_and_counts(client):
    add_user(client, "user-c", "Kamran Aliyev", bio="Hi", socialLinks={"website": "https://k.az"},
             googleRefreshToken="secret-token")
    follow(client, "user-a", "user-c")
    follow(client, "user-b", "user-c", status="pending")
    follow(client, "user-c", "user-b")
    response = client.get(f"{USERS}/user-c", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == {
        "id": "user-c", "name": "Kamran Aliyev", "avatarUrl": None, "bio": "Hi",
        "socialLinks": {"website": "https://k.az"}, "followerCount": 1, "followingCount": 1,
        "followStatus": "following", "isMe": False,
    }
    assert "secret-token" not in response.text
    assert "@listmates.test" not in response.text


@pytest.mark.parametrize("status, shown", [(None, "none"), ("pending", "pending"), ("accepted", "following")])
def test_profile_follow_status(client, status, shown):
    if status:
        follow(client, "user-b", "user-a", status=status)
    assert client.get(f"{USERS}/user-a", headers=auth("b")).json()["data"]["followStatus"] == shown


def test_own_profile(client):
    data = client.get(f"{USERS}/user-a", headers=auth("a")).json()["data"]
    assert data["isMe"] is True
    assert data["followStatus"] == "none"


def test_profile_unknown_user_is_404(client):
    response = client.get(f"{USERS}/user-zzz", headers=auth("a"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "USER_NOT_FOUND"


def test_profile_bad_id_is_400(client):
    assert client.get(f"{USERS}/bad%20id!", headers=auth("a")).status_code == 400


def test_profile_needs_sign_in(client):
    assert client.get(f"{USERS}/user-a").status_code == 401


# --- GET /users/{id}/public-lists -----------------------------------------------------

def test_public_lists_are_only_public_at_most_4(client):
    response = client.get(f"{USERS}/user-a/public-lists", headers=auth("b"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert [lst["id"] for lst in data] == ["list_101", "list_104", "list_105", "list_106"]
    assert all(lst["visibility"] == "public" for lst in data)


def test_public_lists_of_user_b(client):
    data = client.get(f"{USERS}/user-b/public-lists", headers=auth("a")).json()["data"]
    assert [lst["id"] for lst in data] == ["list_201"]


def test_public_lists_unknown_user_is_404(client):
    assert client.get(f"{USERS}/nobody/public-lists", headers=auth("a")).status_code == 404


# --- GET /users?search= ----------------------------------------------------------------

def test_search_by_name_any_case_without_me(client):
    add_user(client, "user-c", "Leyla Aliyeva")
    follow(client, "user-a", "user-c", status="pending")
    response = client.get(USERS, params={"search": "LEYLA"}, headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] == [
        {"id": "user-c", "name": "Leyla Aliyeva", "avatarUrl": None, "followStatus": "pending"},
        {"id": "user-b", "name": "Leyla Hasanova", "avatarUrl": None, "followStatus": "none"},
    ]
    names = [p["name"] for p in client.get(USERS, params={"search": "a"}, headers=auth("a")).json()["data"]]
    assert "Aysel Mammadova" not in names


def test_search_is_not_a_regex(client):
    assert client.get(USERS, params={"search": ".*"}, headers=auth("a")).json()["data"] == []


def test_search_returns_at_most_20(client):
    for number in range(25):
        add_user(client, f"user-x{number}", f"Test Person {number:02d}")
    data = client.get(USERS, params={"search": "test person"}, headers=auth("a")).json()["data"]
    assert len(data) == 20
    assert data[0]["name"] == "Test Person 00"


@pytest.mark.parametrize("params", [{}, {"search": "  "}, {"search": "x" * 51}])
def test_search_needs_text(client, params):
    response = client.get(USERS, params=params, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "search"


# --- PATCH /me -------------------------------------------------------------------------

def test_patch_me_saves_profile(client):
    body = {"bio": "  CS student.  ", "emailOptOut": True,
            "socialLinks": {"instagram": "https://instagram.com/aysel", "website": "", "tiktok": None}}
    response = patch_me(client, body)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["bio"] == "CS student."
    assert data["emailOptOut"] is True
    assert data["socialLinks"] == {"instagram": "https://instagram.com/aysel"}
    profile = client.get(f"{USERS}/user-a", headers=auth("b")).json()["data"]
    assert profile["bio"] == "CS student."


def test_patch_me_keeps_fields_not_sent(client):
    patch_me(client, {"bio": "Hello"})
    data = patch_me(client, {"emailOptOut": True}).json()["data"]
    assert data["bio"] == "Hello"


@pytest.mark.parametrize("body, field", [
    ({"bio": "x" * 161}, "bio"),
    ({"bio": 5}, "bio"),
    ({"socialLinks": {"instagram": "http://instagram.com/a"}}, "socialLinks.instagram"),
    ({"socialLinks": {"website": "javascript:alert(1)"}}, "socialLinks.website"),
    ({"socialLinks": {"github": "https://github.com/a"}}, "socialLinks.github"),
    ({"socialLinks": "https://x.com"}, "socialLinks"),
    ({"emailOptOut": "yes"}, "emailOptOut"),
    ({"name": "New name"}, "name"),
    ({}, "body"),
])
def test_patch_me_invalid_is_400(client, body, field):
    response = patch_me(client, body)
    assert response.status_code == 400
    assert field in [d["field"] for d in response.json()["error"]["details"]]


def test_patch_me_invalid_json_is_400(client):
    response = client.patch("/api/v1/me", content=b"[1]", headers=auth("a"))
    assert response.json()["error"]["code"] == "INVALID_JSON"


def test_patch_me_needs_sign_in(client):
    assert client.patch("/api/v1/me", json={"bio": "x"}).status_code == 401
