"""python -m app.seed: empties the database and loads the demo data (run here against mongomock)."""
import asyncio
from collections import Counter
from datetime import date, timedelta

import pytest

from app import db, seed
from app.config import settings
from app.models import ActivityEvent, Comment, Follow, TodoList, User
from app.models.user import GOOGLE_SUB_INDEX

TODAY = date(2026, 12, 1)


def run_seed(client) -> dict:
    return client.portal.call(seed.seed_database, TODAY)


def load(client, model) -> list:
    async def find():
        return await model.find_all().to_list()
    return client.portal.call(find)


def test_seed_inserts_users_lists_and_follow(client):
    counts = run_seed(client)
    assert counts["users"] == 3 and counts["lists"] == 9 and counts["follows"] == 1
    assert {u.id for u in load(client, User)} == {"user-a", "user-b", "admin"}
    follow = load(client, Follow)[0]
    assert (follow.followerId, follow.followingId, follow.status) == ("user-b", "user-a", "accepted")
    assert follow.acceptedAt is not None


def test_seed_empties_the_database_first(client):
    async def add_junk():
        await Comment(listId="list_101", authorId="user-b", text="old").insert()
        await User.get_motor_collection().database["leftovers"].insert_one({"x": 1})
    client.portal.call(add_junk)

    run_seed(client)
    run_seed(client)  # running twice gives the same result, no duplicates
    assert load(client, Comment) == []
    assert len(load(client, TodoList)) == 9 and len(load(client, Follow)) == 1

    async def leftovers():
        return await User.get_motor_collection().database["leftovers"].count_documents({})
    assert client.portal.call(leftovers) == 0


def test_seed_adds_two_months_of_events_for_both_users(client):
    run_seed(client)
    events = load(client, ActivityEvent)
    assert {e.userId for e in events} == {"user-a", "user-b"}
    days = {e.createdAt.date() for e in events}
    assert min(days) >= TODAY - timedelta(days=seed.DAYS) and max(days) < TODAY
    assert max(days) - min(days) >= timedelta(days=55)
    # Every event type the monthly report uses shows up for both users.
    for user_id in ("user-a", "user-b"):
        types = Counter(e.type for e in events if e.userId == user_id)
        assert set(types) == {"task_created", "task_completed", "task_missed",
                              "nudge_received", "game_played"}
        assert types["task_completed"] > types["task_missed"]


def test_events_point_at_the_users_own_lists(client):
    run_seed(client)
    owners = {lst.id: lst.ownerId for lst in load(client, TodoList)}
    for event in load(client, ActivityEvent):
        if event.listId is not None:
            assert owners[event.listId] == event.userId
        if event.type == "nudge_received":
            assert event.actorId in {"user-a", "user-b"} and event.actorId != event.userId
        if event.type == "game_played":
            assert event.data["kind"] in {"word", "sudoku"}


def test_events_are_the_same_every_run(client):  # client: Beanie must be set up to build documents
    first = [(e.userId, e.type, e.itemId, e.createdAt) for e in seed.build_events("user-a", TODAY)]
    again = [(e.userId, e.type, e.itemId, e.createdAt) for e in seed.build_events("user-a", TODAY)]
    assert first == again


@pytest.mark.parametrize("name", ["production", "admin", "my_listmates", ""])
def test_refuses_other_databases(monkeypatch, name):
    monkeypatch.setattr(settings, "MONGODB_DB", name)
    with pytest.raises(seed.SeedRefused):
        asyncio.run(seed.main())
    assert db.client is None  # it never connected


def test_main_runs_on_a_listmates_database(monkeypatch, capsys):
    monkeypatch.setattr(settings, "MONGODB_DB", "listmates_test")
    asyncio.run(seed.main())
    assert 'Seeded database "listmates_test": 3 users, 9 lists, 1 follows' in capsys.readouterr().out
    assert db.client is None


def test_main_drops_old_collections_and_indexes(monkeypatch):
    """The old unique googleSub_1 index (from before the partial index) must not survive a seed."""
    from mongomock_motor import AsyncMongoMockClient

    monkeypatch.setattr(settings, "MONGODB_DB", "listmates_test")
    old = AsyncMongoMockClient(tz_aware=True)

    async def add_old_index():
        users = old["listmates_test"]["users"]
        await users.create_index("googleSub", name="googleSub_1", unique=True, sparse=True)
        await old["listmates_test"]["leftovers"].insert_one({"x": 1})
    asyncio.run(add_old_index())

    monkeypatch.setattr(db, "_make_client", lambda: old)  # main() connects to this same client
    monkeypatch.setattr(old, "close", lambda: None)  # keep it open to look at it afterwards
    asyncio.run(seed.main())

    async def look():
        database = old["listmates_test"]
        return (await database["users"].index_information(), await database.list_collection_names())
    indexes, collections = asyncio.run(look())
    assert "googleSub_1" not in indexes and GOOGLE_SUB_INDEX in indexes
    assert "leftovers" not in collections
