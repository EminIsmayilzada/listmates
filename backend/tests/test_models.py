"""Beanie models, the list ID counter, notify() and the scheduler, on mongomock."""
import asyncio
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError

from app import db
from app.main import app
from app.models import (ALL_MODELS, ActivityEvent, Follow, Item, Notification, Report,
                        TodoList, User, next_item_ids, next_list_id)
from app.models.user import GOOGLE_SUB_INDEX
from app.notify import notify
from app.scheduler import TIMEZONE, scheduler


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def mongo():
    """A fresh, empty mongomock database with every model registered."""
    run(db.init_db())
    yield
    db.close_db()


def test_init_db_registers_every_collection(mongo):
    names = {model.get_settings().name for model in ALL_MODELS}
    assert names == {"users", "follows", "lists", "comments", "reactions", "nudges", "notifications",
                     "groups", "puzzles", "puzzle_results", "reports", "activity_events", "counters"}


def test_list_ids_start_at_301(mongo):
    assert run(next_list_id()) == "list_301"
    assert run(next_list_id()) == "list_302"


def test_item_ids_start_at_1001_and_come_in_batches(mongo):
    assert run(next_item_ids(2)) == ["item_1001", "item_1002"]
    assert run(next_item_ids(0)) == []
    assert run(next_item_ids(1)) == ["item_1003"]


def test_list_with_items_round_trip(mongo):
    async def scenario():
        scarf_id, book_id = await next_item_ids(2)
        new = TodoList(id=await next_list_id(), ownerId="user-a", title="Gifts",
                       items=[Item(id=scarf_id, text="Scarf", dueDate="2026-12-20"),
                              Item(id=book_id, text="Book", position=1)])
        await new.insert()
        return await TodoList.get("list_301")

    found = run(scenario())
    assert found.visibility == "personal"
    assert found.groupId is None
    assert [item.text for item in found.items] == ["Scarf", "Book"]
    first = found.items[0]
    assert first.id == "item_1001"
    assert first.dueDate == "2026-12-20"
    assert (first.done, first.repeatDaily, first.missedOn, first.assignees, first.calendarEventId) == \
        (False, False, [], [], None)
    assert found.createdAt.tzinfo is not None


def test_list_stored_with_string_id(mongo):
    async def scenario():
        await TodoList(id="list_301", ownerId="user-a", title="Gifts").insert()
        return await TodoList.get_motor_collection().find_one({"_id": "list_301"})

    raw = run(scenario())
    assert raw["ownerId"] == "user-a"


def test_visibility_and_follow_status_are_checked():
    with pytest.raises(ValidationError):
        TodoList(id="list_301", ownerId="user-a", title="Gifts", visibility="secret")
    assert TodoList(id="list_302", ownerId="user-a", title="Team", visibility="group").visibility == "group"
    with pytest.raises(ValidationError):
        Follow(followerId="user-a", followingId="user-b", status="blocked")
    with pytest.raises(ValidationError):
        ActivityEvent(userId="user-a", type="list_viewed")


def test_user_defaults_and_unique_email(mongo):
    async def scenario():
        await User(name="Aysel", email="aysel@example.com").insert()
        await User(name="Copy", email="aysel@example.com").insert()

    user = User(name="Aysel", email="aysel@example.com")
    assert user.id.startswith("user_")
    assert (user.role, user.googleReconnectNeeded, user.emailOptOut, user.currentStreak) == \
        ("user", False, False, 0)
    with pytest.raises(DuplicateKeyError):
        run(scenario())


def test_many_users_without_google_sub(mongo):
    # Real MongoDB failed here (E11000 on googleSub: null) with the old unique sparse index.
    async def scenario():
        await User(name="A", email="a@example.com").insert()
        await User(name="B", email="b@example.com").insert()
        return await User.count()

    assert run(scenario()) == 2


def test_google_sub_is_unique_when_set(mongo):
    async def scenario():
        await User(name="A", email="a@example.com", googleSub="123").insert()
        await User(name="B", email="b@example.com", googleSub="123").insert()

    with pytest.raises(DuplicateKeyError):
        run(scenario())


def test_google_sub_index_is_partial_not_sparse(mongo):
    # mongomock treats an explicit null like a missing field on sparse indexes, so the test above
    # would pass even with the broken sparse index. Check the index definition itself as well.
    info = run(User.get_motor_collection().index_information())
    index = info[GOOGLE_SUB_INDEX]
    assert index["unique"] is True and not index.get("sparse")
    assert index["partialFilterExpression"] == {"googleSub": {"$type": "string"}}
    assert "googleSub_1" not in info


def test_one_follow_per_pair(mongo):
    async def scenario():
        await Follow(followerId="user-a", followingId="user-b").insert()
        await Follow(followerId="user-a", followingId="user-b").insert()

    with pytest.raises(DuplicateKeyError):
        run(scenario())


def test_one_report_per_user_and_month(mongo):
    async def scenario():
        await Report(userId="user-a", month="2026-11").insert()
        await Report(userId="user-b", month="2026-11").insert()
        await Report(userId="user-a", month="2026-11").insert()

    with pytest.raises(DuplicateKeyError):
        run(scenario())


def test_notify_saves_a_notification(mongo):
    async def scenario():
        await notify("user-b", "comment", actor_id="user-a", list_id="list_201", text="Nice list!")
        return await Notification.find(Notification.userId == "user-b").to_list()

    [saved] = run(scenario())
    assert (saved.type, saved.actorId, saved.listId, saved.itemId, saved.text, saved.read) == \
        ("comment", "user-a", "list_201", None, "Nice list!", False)
    assert isinstance(saved.createdAt, datetime)


def test_notify_skips_your_own_actions(mongo):
    async def scenario():
        result = await notify("user-a", "comment", actor_id="user-a", list_id="list_101")
        return result, await Notification.count()

    assert run(scenario()) == (None, 0)


def test_system_notification_has_no_actor(mongo):
    saved = run(notify("user-a", "reconnect_google", text="Sign in with Google again."))
    assert saved.actorId is None


def test_scheduler_uses_baku_time_and_stays_off_in_tests():
    assert str(TIMEZONE) == "Asia/Baku"
    assert str(scheduler.timezone) == "Asia/Baku"
    with TestClient(app):
        assert scheduler.running is False
