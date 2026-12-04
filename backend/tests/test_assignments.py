"""Task assignments in group lists and My tasks (issue #13)."""
import pytest

from app.models import Follow, Notification, User
from tests.conftest import auth


def follow(client, follower, following):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status="accepted").insert())


def add_user(client, user_id, name):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test").insert())


@pytest.fixture
def group_id(client):
    """user-a leads "Study group" with user-b."""
    follow(client, "user-b", "user-a")
    response = client.post("/api/v1/groups", json={"name": "Study group", "memberIds": ["user-b"]},
                           headers=auth("a"))
    return response.json()["data"]["id"]


def create_group_list(client, group_id, items, who="a", title="Group project"):
    body = {"title": title, "visibility": "group", "groupId": group_id, "items": items}
    return client.post("/api/v1/lists", json=body, headers=auth(who))


def put_items(client, lst, items, who="a"):
    body = {"title": lst["title"], "visibility": "group", "groupId": lst["groupId"], "items": items}
    return client.put(f"/api/v1/lists/{lst['id']}", json=body, headers=auth(who))


def assignments(client):
    return client.portal.call(lambda: Notification.find({"type": "assignment"}).to_list())


def my_tasks(client, who="b"):
    response = client.get("/api/v1/me/tasks", headers=auth(who))
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --- Assigning -----------------------------------------------------------------------------

def test_assign_on_create_notifies(client, group_id):
    response = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b", "user-a"]}])
    assert response.status_code == 201
    assert response.json()["data"]["items"][0]["assignees"] == ["user-b", "user-a"]
    [note] = assignments(client)  # not user-a: they assigned themselves
    assert (note.userId, note.actorId, note.listId) == ("user-b", "user-a", response.json()["data"]["id"])
    assert note.text == "Aysel Mammadova assigned you 'Slides' in 'Group project'."


def test_only_newly_assigned_are_notified(client, group_id):
    add_user(client, "user-c", "Kamran Aliyev")
    follow(client, "user-c", "user-a")
    client.patch(f"/api/v1/groups/{group_id}", json={"addMemberIds": ["user-c"]}, headers=auth("a"))
    lst = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b"]}]).json()["data"]
    item = lst["items"][0]
    response = put_items(client, lst, [{**item, "assignees": ["user-b", "user-c"]}])
    assert response.status_code == 200
    assert [n.userId for n in assignments(client)] == ["user-b", "user-c"]


def test_items_sent_without_assignees_keep_them(client, group_id):
    lst = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b"]}]).json()["data"]
    item = {key: value for key, value in lst["items"][0].items() if key != "assignees"}
    response = put_items(client, lst, [{**item, "done": True}])
    assert response.json()["data"]["items"][0]["assignees"] == ["user-b"]
    assert len(assignments(client)) == 1


def test_unassign(client, group_id):
    lst = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b"]}]).json()["data"]
    response = put_items(client, lst, [{**lst["items"][0], "assignees": []}])
    assert response.json()["data"]["items"][0]["assignees"] == []


def test_member_can_assign(client, group_id):
    lst = create_group_list(client, group_id, [{"text": "Slides"}]).json()["data"]
    response = put_items(client, lst, [{**lst["items"][0], "assignees": ["user-a"]}], who="b")
    assert response.status_code == 200
    [note] = assignments(client)
    assert (note.userId, note.actorId) == ("user-a", "user-b")


def test_non_member_cannot_be_assigned(client, group_id):
    response = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["admin"]}])
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "items[0].assignees"


def test_assignees_only_in_group_lists(client):
    body = {"title": "Mine", "items": [{"text": "Slides", "assignees": ["user-b"]}]}
    response = client.post("/api/v1/lists", json=body, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "items[0].assignees"


@pytest.mark.parametrize("assignees", ["user-b", [1], ["bad id!"]])
def test_bad_assignees_are_400(client, group_id, assignees):
    response = create_group_list(client, group_id, [{"text": "Slides", "assignees": assignees}])
    assert response.status_code == 400


def test_non_group_lists_show_no_assignees(client):
    data = client.get("/api/v1/lists/list_101", headers=auth("a")).json()["data"]
    assert "assignees" not in data["items"][0]


def test_removed_member_is_unassigned(client, group_id):
    lst = create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b"]}]).json()["data"]
    client.patch(f"/api/v1/groups/{group_id}", json={"removeMemberIds": ["user-b"]}, headers=auth("a"))
    data = client.get(f"/api/v1/lists/{lst['id']}", headers=auth("a")).json()["data"]
    assert data["items"][0]["assignees"] == []


# --- GET /me/tasks ---------------------------------------------------------------------------

def test_my_tasks_own_and_assigned_sorted_by_due_date(client, group_id):
    create_group_list(client, group_id, [
        {"text": "Slides", "dueDate": "2026-11-17", "assignees": ["user-b"]},
        {"text": "Not mine", "dueDate": "2026-11-01", "assignees": ["user-a"]},
        {"text": "Done", "done": True, "assignees": ["user-b"]},
    ])
    tasks = my_tasks(client)
    # Then user-b's own undone tasks: dated first, the rest in dashboard order (list_201, 202, 203).
    assert [(t["text"], t["dueDate"]) for t in tasks] == [
        ("Slides", "2026-11-17"), ("Email my supervisor", "2026-11-18"), ("Klara and the Sun", None),
        ("Week 3: run 5 min, walk 1", None), ("Write the chapter 2 outline", None),
    ]
    slides = tasks[0]
    assert slides["listTitle"] == "Group project"
    assert slides["groupId"] == group_id
    assert slides["groupName"] == "Study group"
    assert slides["assignees"] == ["user-b"]
    assert tasks[1]["groupId"] is None and tasks[1]["groupName"] is None
    assert tasks[1]["listTitle"] == "Thesis to-dos"


def test_my_tasks_include_own_group_lists(client, group_id):
    create_group_list(client, group_id, [{"text": "Unassigned"}], who="b")
    assert "Unassigned" in [t["text"] for t in my_tasks(client)]
    assert "Unassigned" not in [t["text"] for t in my_tasks(client, who="a")]


def test_my_tasks_after_leaving_the_group(client, group_id):
    create_group_list(client, group_id, [{"text": "Slides", "assignees": ["user-b"]}])
    client.patch(f"/api/v1/groups/{group_id}", json={"removeMemberIds": ["user-b"]}, headers=auth("a"))
    assert "Slides" not in [t["text"] for t in my_tasks(client)]


def test_my_tasks_needs_sign_in(client):
    assert client.get("/api/v1/me/tasks").status_code == 401
