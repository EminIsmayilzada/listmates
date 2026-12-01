"""activity_events logged by the store when tasks are created and completed."""
from conftest import auth

from app.models import ActivityEvent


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
    assert client.put("/api/v1/lists/list_201", json=body, headers=auth("a")).status_code == 404  # not hers
    assert events(client) == []


def test_event_has_a_timestamp(client):
    client.post("/api/v1/lists", json={"title": "One", "items": [{"text": "Task"}]}, headers=auth("a"))

    async def load():
        return await ActivityEvent.find_one({})
    event = client.portal.call(load)
    assert event.createdAt is not None
