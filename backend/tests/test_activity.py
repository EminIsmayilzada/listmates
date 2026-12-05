"""activity_events logged by the store when tasks are created, completed and missed, and whose they are."""
from datetime import datetime

import pytest
from conftest import auth

from app.models import ActivityEvent, Follow, User
from app.report_stats import compute_stats, current_month
from app.scheduler import TIMEZONE, reset_daily_tasks


def events(client) -> list[tuple]:
    """Every activity event as (userId, type, listId, itemId), oldest first."""
    async def load():
        found = await ActivityEvent.find_all().sort("+createdAt", "+_id").to_list()
        return [(e.userId, e.type, e.listId, e.itemId) for e in found]
    return client.portal.call(load)


def test_seed_data_logs_nothing(client):
    assert events(client) == []


def test_creating_a_list_logs_each_task(client):
    body = {"title": "Gifts", "items": [{"text": "Book"}, {"text": "Scarf", "done": True}]}
    client.post("/api/v1/lists", json=body, headers=auth("b"))
    # A task that is already done when created counts as created, not completed.
    assert events(client) == [("user-b", "task_created", "list_301", "item_1001"),
                              ("user-b", "task_created", "list_301", "item_1002")]


def test_list_without_items_logs_nothing(client):
    client.post("/api/v1/lists", json={"title": "Empty"}, headers=auth("a"))
    assert events(client) == []


def test_put_logs_new_and_completed_tasks(client):
    # list_103 has item_6 and item_7, both not done.
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_6", "text": "Prepare for SE midterm", "done": True},
                      {"id": "item_7", "text": "Email Kamran the lab report"},
                      {"text": "Book a study room"}]}
    assert client.put("/api/v1/lists/list_103", json=body, headers=auth("a")).status_code == 200
    assert events(client) == [("user-a", "task_completed", "list_103", "item_6"),
                              ("user-a", "task_created", "list_103", "item_1001")]


def test_completing_again_or_undoing_logs_nothing(client):
    done = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_6", "text": "Prepare for SE midterm", "done": True}]}
    client.put("/api/v1/lists/list_103", json=done, headers=auth("a"))
    client.put("/api/v1/lists/list_103", json=done, headers=auth("a"))  # still done
    undone = {**done, "items": [{**done["items"][0], "done": False}]}
    client.put("/api/v1/lists/list_103", json=undone, headers=auth("a"))  # done -> not done
    assert events(client) == [("user-a", "task_completed", "list_103", "item_6")]


def test_redoing_a_task_logs_it_again(client):
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_6", "text": "Prepare for SE midterm", "done": True}]}
    undone = {**body, "items": [{**body["items"][0], "done": False}]}
    for sent in (body, undone, body):
        client.put("/api/v1/lists/list_103", json=sent, headers=auth("a"))
    assert [e[1] for e in events(client)] == ["task_completed", "task_completed"]


def test_item_with_unknown_id_counts_as_created(client):
    # item_1 belongs to list_101, so in list_103 it is a new task, even if sent as done.
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_1", "text": "Borrowed", "done": True}]}
    client.put("/api/v1/lists/list_103", json=body, headers=auth("a"))
    assert events(client) == [("user-a", "task_created", "list_103", "item_1001")]


def test_admin_edit_logs_for_the_owner(client):
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_6", "text": "Prepare for SE midterm", "done": True}]}
    client.put("/api/v1/lists/list_103", json=body, headers=auth("admin"))
    assert events(client) == [("user-a", "task_completed", "list_103", "item_6")]


def test_failed_request_logs_nothing(client):
    body = {"title": "", "visibility": "personal", "items": [{"text": "New"}]}
    assert client.put("/api/v1/lists/list_103", json=body, headers=auth("a")).status_code == 400
    assert client.put("/api/v1/lists/list_201", json=body, headers=auth("a")).status_code == 403  # not hers
    assert events(client) == []


def test_event_has_a_timestamp(client):
    client.post("/api/v1/lists", json={"title": "One", "items": [{"text": "Task"}]}, headers=auth("a"))

    async def load():
        return await ActivityEvent.find_one({})
    event = client.portal.call(load)
    assert event.createdAt is not None


# --- Group lists: who gets the credit ----------------------------------------------------------
# user-a leads "Study group" with user-b (and user-c where a test needs a second member).
# An edit by a member of the list's group is that member's activity, not the owner's.

def follow(client, follower, following):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status="accepted").insert())


def add_user(client, user_id, name):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test").insert())


def make_group(client, member_ids=("user-b",)) -> str:
    for member in member_ids:
        follow(client, member, "user-a")
    response = client.post("/api/v1/groups", json={"name": "Study group", "memberIds": list(member_ids)},
                           headers=auth("a"))
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def make_group_list(client, group_id, items) -> dict:
    """user-a's group list. Its tasks are logged as user-a's task_created; the events are cleared."""
    body = {"title": "Group project", "visibility": "group", "groupId": group_id, "items": items}
    response = client.post("/api/v1/lists", json=body, headers=auth("a"))
    assert response.status_code == 201, response.text

    async def clear():
        await ActivityEvent.find_all().delete()
    client.portal.call(clear)
    return response.json()["data"]


def put_items(client, lst, items, who):
    body = {"title": lst["title"], "visibility": "group", "groupId": lst["groupId"], "items": items}
    response = client.put(f"/api/v1/lists/{lst['id']}", json=body, headers=auth(who))
    assert response.status_code == 200, response.text
    return response.json()["data"]


@pytest.fixture
def group_list(client) -> dict:
    """list_301: user-a's group list with one task, item_1001 "Slides", not done."""
    return make_group_list(client, make_group(client), [{"text": "Slides"}])


def test_member_completing_a_group_task_logs_for_the_member(client, group_list):
    put_items(client, group_list, [{"id": "item_1001", "text": "Slides", "done": True}], who="b")
    assert events(client) == [("user-b", "task_completed", "list_301", "item_1001")]


def test_member_adding_a_group_task_logs_for_the_member(client, group_list):
    put_items(client, group_list, [{"id": "item_1001", "text": "Slides"}, {"text": "Poster"}], who="b")
    assert events(client) == [("user-b", "task_created", "list_301", "item_1002")]


def test_owner_completing_a_group_task_logs_for_the_owner(client, group_list):
    put_items(client, group_list, [{"id": "item_1001", "text": "Slides", "done": True}], who="a")
    assert events(client) == [("user-a", "task_completed", "list_301", "item_1001")]


def test_admin_outside_the_group_logs_for_the_owner(client, group_list):
    put_items(client, group_list, [{"id": "item_1001", "text": "Slides", "done": True}, {"text": "Poster"}],
              who="admin")
    assert events(client) == [("user-a", "task_completed", "list_301", "item_1001"),
                              ("user-a", "task_created", "list_301", "item_1002")]


def test_member_completion_counts_in_the_members_report_not_the_owners(client, group_list):
    put_items(client, group_list, [{"id": "item_1001", "text": "Slides", "done": True}], who="b")
    month = current_month()
    assert client.portal.call(compute_stats, "user-b", month)["tasksCompleted"] == 1
    assert client.portal.call(compute_stats, "user-a", month)["tasksCompleted"] == 0


def test_missed_daily_group_task_logs_for_each_assignee_or_the_owner(client):
    add_user(client, "user-c", "Kamran Aliyev")
    group_id = make_group(client, ("user-b", "user-c"))
    make_group_list(client, group_id, [
        {"text": "Stand-up notes", "repeatDaily": True, "assignees": ["user-b", "user-c"]},  # item_1001
        {"text": "Water the plant", "repeatDaily": True},  # item_1002, nobody assigned
    ])
    client.portal.call(reset_daily_tasks, datetime(2026, 12, 1, 0, 0, tzinfo=TIMEZONE))
    missed = [event for event in events(client) if event[2] == "list_301"]  # seed list_102 misses too
    assert missed == [("user-b", "task_missed", "list_301", "item_1001"),
                      ("user-c", "task_missed", "list_301", "item_1001"),
                      ("user-a", "task_missed", "list_301", "item_1002")]
