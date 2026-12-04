"""Groups and group lists (issue #12)."""
import pytest

from app.models import Follow, Group, Notification, TodoList, User
from tests.conftest import auth

URL = "/api/v1/groups"


def follow(client, follower, following, status="accepted"):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status=status).insert())


def add_user(client, user_id, name):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test").insert())


def create(client, name="Study group", members=("user-b",), who="a"):
    return client.post(URL, json={"name": name, "memberIds": list(members)}, headers=auth(who))


@pytest.fixture
def group_id(client):
    """user-a leads "Study group" with user-b."""
    follow(client, "user-b", "user-a")
    response = create(client)
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def group_list(client, group_id, who="a", title="Group plan"):
    body = {"title": title, "visibility": "group", "groupId": group_id, "items": [{"text": "Slides"}]}
    response = client.post("/api/v1/lists", json=body, headers=auth(who))
    assert response.status_code == 201, response.text
    return response.json()["data"]


def notes(client, type="group_added"):
    return client.portal.call(lambda: Notification.find({"type": type}).to_list())


# --- POST /groups -------------------------------------------------------------------------

def test_create_group_notifies_members(client):
    follow(client, "user-b", "user-a")
    response = create(client, name="  Study group  ")
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["name"] == "Study group"
    assert data["leaderId"] == "user-a"
    assert data["memberIds"] == ["user-a", "user-b"]
    assert data["isLeader"] is True
    assert [m["id"] for m in data["members"]] == ["user-a", "user-b"]
    assert data["members"][0]["isLeader"] is True
    assert data["lists"] == []
    assert response.headers["Location"] == f"{URL}/{data['id']}"
    [note] = notes(client)
    assert (note.userId, note.actorId, note.groupId) == ("user-b", "user-a", data["id"])
    assert note.text == "Aysel Mammadova added you to the group 'Study group'."


def test_create_group_alone(client):
    response = create(client, members=())
    assert response.status_code == 201
    assert response.json()["data"]["memberIds"] == ["user-a"]
    assert notes(client) == []


def test_leader_in_member_ids_is_ignored(client):
    follow(client, "user-b", "user-a")
    data = create(client, members=("user-a", "user-b", "user-b")).json()["data"]
    assert data["memberIds"] == ["user-a", "user-b"]


@pytest.mark.parametrize("status", [None, "pending"])
def test_members_must_follow_the_leader(client, status):
    if status:
        follow(client, "user-b", "user-a", status=status)
    follow(client, "user-a", "user-b")  # the leader following them is not enough
    response = create(client)
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "memberIds[0]"
    assert client.portal.call(lambda: Group.find_all().to_list()) == []


@pytest.mark.parametrize("body, field", [
    ({"memberIds": []}, "name"), ({"name": "  "}, "name"), ({"name": "x" * 61}, "name"),
    ({"name": "ok", "memberIds": "user-b"}, "memberIds"), ({"name": "ok", "memberIds": ["bad id!"]}, "memberIds"),
    ({"name": "ok", "leaderId": "user-b"}, "leaderId"),
])
def test_invalid_group_body_is_400(client, body, field):
    response = client.post(URL, json=body, headers=auth("a"))
    assert response.status_code == 400
    assert field in [d["field"] for d in response.json()["error"]["details"]]


def test_groups_need_sign_in(client):
    assert client.post(URL, json={"name": "x"}).status_code == 401
    assert client.get(URL).status_code == 401


# --- GET /groups and /groups/{id} -------------------------------------------------------------

def test_list_my_groups(client, group_id):
    create(client, name="Solo", members=(), who="admin")
    assert [g["id"] for g in client.get(URL, headers=auth("a")).json()["data"]] == [group_id]
    data = client.get(URL, headers=auth("b")).json()["data"]
    assert [g["id"] for g in data] == [group_id]
    assert data[0]["isLeader"] is False


def test_get_group_shows_members_and_lists(client, group_id):
    created = group_list(client, group_id)
    group_list(client, group_id, who="b", title="Leyla's part")
    data = client.get(f"{URL}/{group_id}", headers=auth("b")).json()["data"]
    assert [m["name"] for m in data["members"]] == ["Aysel Mammadova", "Leyla Hasanova"]
    assert [lst["id"] for lst in data["lists"]][0] == created["id"]
    assert len(data["lists"]) == 2
    assert "email" not in data["members"][0]


def test_non_member_gets_404(client, group_id):
    response = client.get(f"{URL}/{group_id}", headers=auth("admin"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "GROUP_NOT_FOUND"


def test_unknown_and_bad_group_ids(client):
    assert client.get(f"{URL}/{'a' * 24}", headers=auth("a")).status_code == 404
    assert client.get(f"{URL}/nope", headers=auth("a")).status_code == 400


# --- PATCH /groups/{id} -------------------------------------------------------------------------

def test_rename_and_add_member(client, group_id):
    add_user(client, "user-c", "Kamran Aliyev")
    follow(client, "user-c", "user-a")
    response = client.patch(f"{URL}/{group_id}", json={"name": "Final team", "addMemberIds": ["user-c", "user-b"]},
                            headers=auth("a"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Final team"
    assert data["memberIds"] == ["user-a", "user-b", "user-c"]
    assert [n.userId for n in notes(client)] == ["user-b", "user-c"]  # user-b only when the group was made


def test_add_non_follower_is_400(client, group_id):
    add_user(client, "user-c", "Kamran Aliyev")
    response = client.patch(f"{URL}/{group_id}", json={"addMemberIds": ["user-c"]}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "addMemberIds[0]"


def test_remove_member_loses_access_to_group_lists(client, group_id):
    lst = group_list(client, group_id)
    assert client.get(f"/api/v1/lists/{lst['id']}", headers=auth("b")).status_code == 200
    response = client.patch(f"{URL}/{group_id}", json={"removeMemberIds": ["user-b"]}, headers=auth("a"))
    assert response.json()["data"]["memberIds"] == ["user-a"]
    assert client.get(f"/api/v1/lists/{lst['id']}", headers=auth("b")).status_code == 404
    assert client.get(f"{URL}/{group_id}", headers=auth("b")).status_code == 404


def test_leader_cannot_be_removed(client, group_id):
    response = client.patch(f"{URL}/{group_id}", json={"removeMemberIds": ["user-a"]}, headers=auth("a"))
    assert response.status_code == 400


def test_removing_a_non_member_is_400(client, group_id):
    response = client.patch(f"{URL}/{group_id}", json={"removeMemberIds": ["admin"]}, headers=auth("a"))
    assert response.status_code == 400


def test_member_cannot_patch(client, group_id):
    assert client.patch(f"{URL}/{group_id}", json={"name": "Mine"}, headers=auth("b")).status_code == 403


def test_non_member_patch_is_404(client, group_id):
    assert client.patch(f"{URL}/{group_id}", json={"name": "Mine"}, headers=auth("admin")).status_code == 404


def test_empty_patch_is_400(client, group_id):
    assert client.patch(f"{URL}/{group_id}", json={}, headers=auth("a")).status_code == 400


# --- DELETE /groups/{id} ---------------------------------------------------------------------------

def test_leader_deletes_group_and_lists_become_personal(client, group_id):
    lst = group_list(client, group_id, who="b")
    response = client.delete(f"{URL}/{group_id}", headers=auth("a"))
    assert response.status_code == 200
    assert client.get(f"{URL}/{group_id}", headers=auth("a")).status_code == 404
    kept = client.portal.call(TodoList.get, lst["id"])
    assert (kept.ownerId, kept.visibility, kept.groupId) == ("user-b", "personal", None)


def test_member_cannot_delete(client, group_id):
    assert client.delete(f"{URL}/{group_id}", headers=auth("b")).status_code == 403


# --- Group lists: editable by every member -----------------------------------------------------------

def test_member_can_edit_a_group_list(client, group_id):
    lst = group_list(client, group_id)
    body = {"title": lst["title"], "visibility": "group", "groupId": group_id,
            "items": [{**lst["items"][0], "done": True}, {"text": "Rehearse"}]}
    response = client.put(f"/api/v1/lists/{lst['id']}", json=body, headers=auth("b"))
    assert response.status_code == 200
    assert [i["text"] for i in response.json()["data"]["items"]] == ["Slides", "Rehearse"]
    assert response.json()["data"]["ownerId"] == "user-a"


def test_member_can_save_notes_and_reorder(client, group_id):
    lst = group_list(client, group_id)
    assert client.put(f"/api/v1/lists/{lst['id']}/notes", json={"notes": []}, headers=auth("b")).status_code == 200
    order = {"itemIds": [lst["items"][0]["id"]]}
    assert client.put(f"/api/v1/lists/{lst['id']}/items/order", json=order, headers=auth("b")).status_code == 200


def test_member_cannot_change_visibility_or_delete(client, group_id):
    lst = group_list(client, group_id)
    body = {"title": lst["title"], "visibility": "public", "items": []}
    assert client.put(f"/api/v1/lists/{lst['id']}", json=body, headers=auth("b")).status_code == 403
    assert client.delete(f"/api/v1/lists/{lst['id']}", headers=auth("b")).status_code == 403


def test_non_member_cannot_add_lists_to_the_group(client, group_id):
    lst = group_list(client, group_id)
    assert client.get(f"/api/v1/lists/{lst['id']}", headers=auth("admin")).status_code == 200  # admin sees all
    follow(client, "admin", "user-a")
    body = {"title": "x" * 5, "visibility": "group", "groupId": group_id, "items": []}
    # admin is not in the group, so they can't make a list in it
    assert client.post("/api/v1/lists", json=body, headers=auth("admin")).status_code == 400
