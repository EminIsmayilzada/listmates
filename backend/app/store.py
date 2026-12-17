"""Data access for lists, on MongoDB through the Beanie models.

The endpoints only talk to these functions, and they get back plain dicts that
look exactly like the API JSON (docs/API.md, section 7). Every function is async.
"""
import re
from datetime import date, datetime, timezone

from beanie import PydanticObjectId
from pymongo.errors import DuplicateKeyError

from app.mock_data import USERS, seed_lists
from app.models import (ActivityEvent, Comment, Counter, Follow, Group, Item, Notification, Nudge, Puzzle,
                        PuzzleResult, Reaction, Report, TodoList, User, next_item_ids, next_list_id)
from app.models.activity import ActivityType
from app.models.base import utcnow
from app.models.puzzle import PuzzleKind

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
# missedOn is read-only: only the nightly job (app/scheduler.py) adds days to it.
API_ITEM_FIELDS = ("id", "text", "done", "dueDate", "repeatDaily", "missedOn")


# --- Seed data ---------------------------------------------------------------

async def reset() -> None:
    """Empty the collections the tests write to, then load the seed data. Used by the tests."""
    for model in (User, TodoList, Counter, ActivityEvent, Follow, Group, Report, Puzzle, PuzzleResult,
                  Notification, Comment, Reaction, Nudge):
        await model.get_motor_collection().delete_many({})
    await insert_seed_data()


async def seed_if_empty() -> None:
    """Load the seed data on startup, but only into an empty database."""
    if await TodoList.count() == 0 and await User.count() == 0:
        await insert_seed_data()


async def insert_seed_data() -> None:
    """Insert the 3 mock users and the 9 seed lists. Also used by app/seed.py."""
    await User.insert_many([User(id=u["id"], name=u["name"], email=u["email"], role=u["role"])
                            for u in USERS.values()])
    lists = []
    for seed in seed_lists().values():
        items = [Item(position=index, **item) for index, item in enumerate(seed["items"])]
        lists.append(TodoList(**{**seed, "items": items,
                                 "createdAt": _parse_time(seed["createdAt"]),
                                 "updatedAt": _parse_time(seed["updatedAt"])}))
    await TodoList.insert_many(lists)


# --- Converting between documents and API dicts ------------------------------

def _parse_time(text: str) -> datetime:
    return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=timezone.utc)


def _format_time(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime(TIME_FORMAT)


def _to_api(doc: TodoList) -> dict:
    """The list as the API shows it. Internal fields (position, calendarEventId) stay hidden.
    Items of group lists also have their assignees (user IDs)."""
    fields = API_ITEM_FIELDS + ("assignees",) if doc.visibility == "group" else API_ITEM_FIELDS
    return {
        "id": doc.id, "ownerId": doc.ownerId, "title": doc.title,
        "description": doc.description, "visibility": doc.visibility,
        "groupId": None if doc.groupId is None else str(doc.groupId),
        "items": [{field: getattr(item, field) for field in fields}
                  for item in sorted(doc.items, key=lambda item: item.position)],
        "notes": doc.notes,
        "createdAt": _format_time(doc.createdAt), "updatedAt": _format_time(doc.updatedAt),
    }


async def _build_items(sent: list[dict], old: list[Item], group_list: bool = False) -> list[Item]:
    """Turn the validated items into Item documents.

    An item whose id belongs to this list keeps that id (and its hidden fields such as
    missedOn). Items without an id, with an id this list does not have, or repeating an
    id already used in this request get a new server-made id.

    Assignees are kept when an item is sent without them, and dropped unless it is a group list.
    """
    old_by_id = {item.id: item for item in old}
    kept_ids: list[str | None] = []  # one entry per sent item; None means "needs a new id"
    for item in sent:
        item_id = item.get("id")
        kept_ids.append(item_id if item_id in old_by_id and item_id not in kept_ids else None)
    new_ids = iter(await next_item_ids(kept_ids.count(None)))

    items = []
    for position, (item, item_id) in enumerate(zip(sent, kept_ids)):
        values = {"text": item["text"], "done": item["done"], "dueDate": item["dueDate"],
                  "repeatDaily": item["repeatDaily"], "position": position}
        assignees = item.get("assignees")
        if assignees is None:
            assignees = [] if item_id is None else old_by_id[item_id].assignees
        values["assignees"] = list(assignees) if group_list else []
        if item_id is None:
            items.append(Item(id=next(new_ids), **values))
        else:
            items.append(old_by_id[item_id].model_copy(update=values))
    return items


# --- Activity events ---------------------------------------------------------

async def log_activity(user_id: str, type: ActivityType, list_id: str | None = None,
                       item_id: str | None = None, **extra) -> None:
    """Save one activity_events document. The AI monthly report is built only from these.

    `extra` holds the optional actorId and data fields (e.g. who sent a nudge, a game score).
    """
    await ActivityEvent(userId=user_id, type=type, listId=list_id, itemId=item_id, **extra).insert()


async def find_activity(user_id: str, start: datetime, end: datetime) -> list[dict]:
    """This user's activity events with start <= createdAt < end, oldest first, as plain dicts
    with type, createdAt (UTC), itemId and data. Used by app/report_stats.py."""
    cursor = ActivityEvent.get_motor_collection().find(
        {"userId": user_id, "createdAt": {"$gte": start, "$lt": end}},
        {"_id": 0, "type": 1, "createdAt": 1, "itemId": 1, "data": 1},
    ).sort([("createdAt", 1), ("_id", 1)])
    return await cursor.to_list(length=None)


async def count_activity(type: ActivityType, start: datetime, end: datetime) -> int:
    """How many activity events of this type, for every user, have start <= createdAt < end. For the
    tasks_completed monitoring rule (app/monitoring.py)."""
    return await ActivityEvent.get_motor_collection().count_documents(
        {"type": type, "createdAt": {"$gte": start, "$lt": end}})


async def users_with_activity(start: datetime, end: datetime) -> list[str]:
    """IDs of the users with at least one activity event with start <= createdAt < end, sorted."""
    ids = await ActivityEvent.get_motor_collection().distinct(
        "userId", {"createdAt": {"$gte": start, "$lt": end}})
    return sorted(ids)


async def _log_item_changes(doc: TodoList, old: list[Item], user_id: str) -> None:
    """task_created for each new item, task_completed for each kept item that went from not done to done.

    The events belong to user_id: the person credited with the change (the list's owner, or a group
    member who edited a group list; see replace_list in app/routes/lists.py). A new item that is
    already done counts as created only.
    """
    old_by_id = {item.id: item for item in old}
    for item in doc.items:
        before = old_by_id.get(item.id)
        if before is None:
            await log_activity(user_id, "task_created", doc.id, item.id)
        elif item.done and not before.done:
            await log_activity(user_id, "task_completed", doc.id, item.id)


# --- Lists -------------------------------------------------------------------

async def find_lists(owner_id: str | None = None, visibility: str | None = None) -> list[dict]:
    """Lists matching the filters. owner_id=None means every owner.

    One owner's lists come in the order they chose (position). Positions of different owners
    cannot be compared, so lists of every owner come oldest first.
    """
    query = {}
    if owner_id is not None:
        query["ownerId"] = owner_id
    if visibility is not None:
        query["visibility"] = visibility
    order = ["+createdAt", "+_id"] if owner_id is None else ["+position", "+createdAt", "+_id"]
    found = await TodoList.find(query).sort(*order).to_list()
    return [_to_api(doc) for doc in found]


async def get_list(list_id: str) -> dict | None:
    doc = await TodoList.get(list_id)
    return None if doc is None else _to_api(doc)


async def create_list(owner_id: str, fields: dict) -> dict:
    """Save a new list after the owner's other lists. `fields` comes from check_list_body."""
    now = utcnow()
    last = await TodoList.find({"ownerId": owner_id}).sort("-position").first_or_none()
    doc = TodoList(id=await next_list_id(), ownerId=owner_id, title=fields["title"],
                   description=fields["description"], visibility=fields["visibility"],
                   groupId=fields["groupId"], position=0 if last is None else last.position + 1,
                   items=await _build_items(fields["items"], old=[],
                                            group_list=fields["visibility"] == "group"),
                   notes=fields.get("notes") or [],
                   createdAt=now, updatedAt=now)
    await doc.insert()
    await _log_item_changes(doc, old=[], user_id=owner_id)  # only the owner can create a list
    return _to_api(doc)


async def replace_list(list_id: str, fields: dict, credit_user_id: str) -> dict:
    """Replace a list's fields. id, ownerId and createdAt never change.

    New and newly completed tasks are logged as activity of credit_user_id (the route decides who).
    """
    doc = await TodoList.get(list_id)
    old_items = doc.items
    doc.title = fields["title"]
    doc.description = fields["description"]
    doc.visibility = fields["visibility"]
    doc.groupId = None if fields["groupId"] is None else PydanticObjectId(fields["groupId"])
    doc.items = await _build_items(fields["items"], old=old_items,
                                   group_list=fields["visibility"] == "group")
    if fields.get("notes") is not None:  # left out of the body: keep the notes
        doc.notes = fields["notes"]
    doc.updatedAt = utcnow()
    await doc.save()
    await _log_item_changes(doc, old=old_items, user_id=credit_user_id)
    return _to_api(doc)


async def save_notes(list_id: str, notes: list[dict]) -> dict:
    """Replace only the list's notes (the editor autosaves often, so tasks are left alone)."""
    await TodoList.get_motor_collection().update_one(
        {"_id": list_id}, {"$set": {"notes": notes, "updatedAt": utcnow()}})
    return _to_api(await TodoList.get(list_id))


async def list_ids_of(owner_id: str) -> list[str]:
    """The IDs of every list this user owns."""
    return [doc.id for doc in await TodoList.find({"ownerId": owner_id}).to_list()]


async def reorder_lists(owner_id: str, list_ids: list[str]) -> list[dict]:
    """Save the owner's dashboard order and return their lists in it. updatedAt stays the same."""
    # One update per list: mongomock's bulk_write does not work with our pymongo version.
    for position, list_id in enumerate(list_ids):
        await TodoList.get_motor_collection().update_one(
            {"_id": list_id, "ownerId": owner_id}, {"$set": {"position": position}})
    return await find_lists(owner_id=owner_id)


async def reorder_items(list_id: str, item_ids: list[str]) -> dict:
    """Save the order of a list's items. An item missing from item_ids goes to the end."""
    doc = await TodoList.get(list_id)
    rank = {item_id: position for position, item_id in enumerate(item_ids)}
    doc.items.sort(key=lambda item: rank.get(item.id, len(rank)))
    for position, item in enumerate(doc.items):
        item.position = position
    doc.updatedAt = utcnow()
    await doc.save()
    return _to_api(doc)


async def reset_daily_items(missed_day: date, missed_at: datetime) -> None:
    """Record missed_day on every daily item that is not done, then set the done ones back to not done.

    Each missed item also gets a task_missed event dated missed_at: one per assignee for a task of a
    group list that has assignees, otherwise one for the list's owner. updatedAt stays the same: nobody edited the list. Every item is changed with its own atomic
    update that checks its state again, so the job never overwrites a user's edit.
    """
    lists = TodoList.get_motor_collection()
    day = missed_day.isoformat()

    def matching(doc: TodoList, item: Item, **state) -> dict:
        return {"_id": doc.id, "items": {"$elemMatch": {"id": item.id, "repeatDaily": True, **state}}}

    for doc in await TodoList.find({"items.repeatDaily": True}).to_list():
        for item in doc.items:
            if not item.repeatDaily:
                continue
            if item.done:
                await lists.update_one(matching(doc, item, done=True), {"$set": {"items.$.done": False}})
                continue
            result = await lists.update_one(matching(doc, item, done=False, missedOn={"$ne": day}),
                                            {"$push": {"items.$.missedOn": day}})
            if result.modified_count:  # 0 when this day is already recorded
                missed_by = item.assignees if doc.visibility == "group" and item.assignees else [doc.ownerId]
                for user_id in dict.fromkeys(missed_by):  # each person once, in order
                    await log_activity(user_id, "task_missed", doc.id, item.id, createdAt=missed_at)


async def delete_list(list_id: str) -> None:
    """Delete the list with its comments and reactions."""
    await TodoList.find({"_id": list_id}).delete()
    await Comment.get_motor_collection().delete_many({"listId": list_id})
    await Reaction.get_motor_collection().delete_many({"listId": list_id})


# --- Google Calendar (app/calendar_sync.py) -------------------------------------------------

async def list_for_calendar(list_id: str) -> dict | None:
    """The list's title and tasks with their hidden calendarEventId, for app/calendar_sync.py only
    (calendarEventId never goes out through the API). None if the list does not exist."""
    doc = await TodoList.get(list_id)
    if doc is None:
        return None
    return {"id": doc.id, "ownerId": doc.ownerId, "title": doc.title,
            "items": [{"id": item.id, "text": item.text, "dueDate": item.dueDate,
                       "calendarEventId": item.calendarEventId} for item in doc.items]}


async def owned_list_ids(owner_id: str) -> list[str]:
    """The IDs of every list this user owns (their group lists too), for app/calendar_sync.py."""
    found = await TodoList.get_motor_collection().find({"ownerId": owner_id}, {"_id": 1}).to_list(length=None)
    return [doc["_id"] for doc in found]


async def set_calendar_event_id(list_id: str, item_id: str, event_id: str | None) -> bool:
    """Save (or clear, with None) the task's Google Calendar event ID. updatedAt stays the same:
    nobody edited the list. False if the list no longer has that task."""
    result = await TodoList.get_motor_collection().update_one(
        {"_id": list_id, "items.id": item_id}, {"$set": {"items.$.calendarEventId": event_id}})
    return result.matched_count == 1


async def count_public(owner_id: str, exclude_id: str | None = None) -> int:
    """How many Public lists this owner has, not counting exclude_id."""
    query = {"ownerId": owner_id, "visibility": "public"}
    if exclude_id is not None:
        query["_id"] = {"$ne": exclude_id}
    return await TodoList.find(query).count()


async def count_lists() -> int:
    return await TodoList.count()


# --- Follows and groups ------------------------------------------------------

async def is_accepted_follower(follower_id: str, following_id: str) -> bool:
    """Does follower_id follow following_id? A pending request does not count."""
    return await Follow.find_one({"followerId": follower_id, "followingId": following_id,
                                  "status": "accepted"}) is not None


async def following_ids(user_id: str) -> list[str]:
    """IDs of the people this user follows (accepted only; pending requests don't count)."""
    found = await Follow.find({"followerId": user_id, "status": "accepted"}).to_list()
    return [follow.followingId for follow in found]


async def is_group_member(user_id: str, group_id: str) -> bool:
    """Does this user lead or belong to the group? False when the group does not exist."""
    group = await Group.get(PydanticObjectId(group_id))
    return group is not None and (group.leaderId == user_id or user_id in group.memberIds)


# --- Monthly reports ---------------------------------------------------------

def report_to_api(doc: Report) -> dict:
    """A report as GET /reports/{month} shows it. userId is left out: it is always the caller."""
    return {"month": doc.month, "stats": doc.stats, "ai": doc.ai, "text": doc.text,
            "createdAt": _format_time(doc.createdAt), "updatedAt": _format_time(doc.updatedAt)}


async def report_exists(user_id: str, month: str) -> bool:
    return await Report.find_one({"userId": user_id, "month": month}) is not None


async def get_report(user_id: str, month: str) -> dict | None:
    """This user's report for the month, or None. Nobody can read another user's report."""
    doc = await Report.find_one({"userId": user_id, "month": month})
    return None if doc is None else report_to_api(doc)


async def list_reports(user_id: str) -> list[dict]:
    """A short entry per report of this user, newest month first."""
    found = await Report.find({"userId": user_id}).sort("-month").to_list()
    return [{"month": doc.month, "headline": (doc.ai or {}).get("headline"),
             "createdAt": _format_time(doc.createdAt)} for doc in found]


async def save_report(user_id: str, month: str, stats: dict, ai: dict | None, text: str) -> Report:
    """Create the user's report for the month, or replace its stats, ai and text.

    One atomic upsert (userId + month is a unique index), so two quick "Generate now" clicks never
    make two reports. createdAt is set only the first time; updatedAt every time.
    """
    now = utcnow()
    await Report.get_motor_collection().update_one(
        {"userId": user_id, "month": month},
        {"$set": {"stats": stats, "ai": ai, "text": text, "updatedAt": now},
         "$setOnInsert": {"createdAt": now}},
        upsert=True)
    return await Report.find_one({"userId": user_id, "month": month})


# --- Daily games -------------------------------------------------------------

async def get_or_create_puzzle(day: str, kind: PuzzleKind, data: dict, solution: dict) -> Puzzle:
    """The puzzle of this kind for the day ("YYYY-MM-DD", Baku), made on first use.

    (date, kind) is a unique index: if another request makes it at the same moment, our insert
    fails with DuplicateKeyError and we read theirs instead.
    """
    found = await Puzzle.find_one({"date": day, "kind": kind})
    if found is not None:
        return found
    puzzle = Puzzle(date=day, kind=kind, data=data, solution=solution)
    try:
        await puzzle.insert()
    except DuplicateKeyError:
        return await Puzzle.find_one({"date": day, "kind": kind})
    return puzzle


async def get_puzzle_result(puzzle_id: PydanticObjectId, user_id: str) -> PuzzleResult | None:
    return await PuzzleResult.find_one({"puzzleId": puzzle_id, "userId": user_id})


async def start_puzzle_result(puzzle: Puzzle, user_id: str) -> PuzzleResult:
    """The user's result for the puzzle, made (with startedAt = now) on their first move.

    (puzzleId, userId) is a unique index, so two first moves at once still make only one.
    """
    found = await get_puzzle_result(puzzle.id, user_id)
    if found is not None:
        return found
    result = PuzzleResult(puzzleId=puzzle.id, userId=user_id, kind=puzzle.kind, date=puzzle.date,
                          startedAt=utcnow())
    try:
        await result.insert()
    except DuplicateKeyError:
        return await get_puzzle_result(puzzle.id, user_id)
    return result


async def add_word_guess(result_id: PydanticObjectId, guesses_before: int, guess: str,
                         finish: dict | None) -> bool:
    """Add a guess to an unfinished word game, and finish it if `finish` is given
    (solved, score, durationSeconds, finishedAt).

    Only applies if the game still has exactly `guesses_before` guesses and is not finished, so two
    guesses sent at once can never add a 7th guess or finish the game twice. Returns False when
    another request changed the game first; read it again and decide anew.
    """
    update: dict = {"$push": {"guesses": guess}}
    if finish is not None:
        update["$set"] = {"finished": True, **finish}
    outcome = await PuzzleResult.get_motor_collection().update_one(
        {"_id": result_id, "finished": False, "guesses": {"$size": guesses_before}}, update)
    return outcome.modified_count == 1


async def add_sudoku_check(result_id: PydanticObjectId, checks_before: int, finish: dict | None) -> bool:
    """Count one more check on an unsolved Sudoku, and finish it if `finish` is given
    (solved, score, durationSeconds, finishedAt).

    Only applies if the game still has exactly `checks_before` checks and is not finished, so two
    checks sent at once are both counted and the game is finished only once. Returns False when
    another request changed the game first; read it again and decide anew.
    """
    update: dict = {"$set": {"checks": checks_before + 1}}
    if finish is not None:
        update["$set"].update({"finished": True, **finish})
    outcome = await PuzzleResult.get_motor_collection().update_one(
        {"_id": result_id, "finished": False, "checks": checks_before}, update)
    return outcome.modified_count == 1


async def get_puzzle_results(puzzle_id: PydanticObjectId, user_ids: list[str]) -> dict[str, PuzzleResult]:
    """These users' results for the puzzle, keyed by user ID. Users who haven't played are missing."""
    found = await PuzzleResult.find({"puzzleId": puzzle_id, "userId": {"$in": user_ids}}).to_list()
    return {result.userId: result for result in found}


async def get_streak(user_id: str) -> dict | None:
    """{currentStreak, longestStreak, lastStreakDate} as saved, or None for an unknown user."""
    doc = await User.get(user_id)
    if doc is None:
        return None
    return {"currentStreak": doc.currentStreak, "longestStreak": doc.longestStreak,
            "lastStreakDate": doc.lastStreakDate}


async def save_streak(user_id: str, expected_last: str | None, current: int, longest: int,
                      last: str) -> bool:
    """Save the new streak only if lastStreakDate is still `expected_last` (nobody else updated it
    since we read it). Returns False otherwise."""
    outcome = await User.get_motor_collection().update_one(
        {"_id": user_id, "lastStreakDate": expected_last},
        {"$set": {"currentStreak": current, "longestStreak": longest, "lastStreakDate": last}})
    return outcome.matched_count == 1


# --- Notifications -----------------------------------------------------------

async def reminded_user_ids(actor_id: str, start: datetime, end: datetime) -> set[str]:
    """Whom actor_id sent a game_reminder notification with start <= createdAt < end."""
    ids = await Notification.get_motor_collection().distinct(
        "userId", {"type": "game_reminder", "actorId": actor_id, "createdAt": {"$gte": start, "$lt": end}})
    return set(ids)


def link_for(doc: Notification) -> str | None:
    """Where clicking the notification goes: a frontend path, or the meeting's https link.
    None when there is nothing to open (e.g. the list was not saved on it)."""
    if doc.type == "meeting" and doc.url and doc.url.startswith("https://"):
        return doc.url
    if doc.listId:
        return f"/lists/{doc.listId}" + (f"?item={doc.itemId}" if doc.itemId else "")
    if doc.type == "follow_request":
        return "/profile?tab=requests"
    if doc.type == "follow_accepted" and doc.actorId:
        return f"/users/{doc.actorId}"
    if doc.type == "game_reminder":
        return "/game"
    if doc.type in ("group_added", "meeting"):
        return f"/groups/{doc.groupId}" if doc.groupId else "/groups"
    if doc.type in ("nudge", "assignment"):
        return "/tasks"
    return None


def _notification_to_api(doc: Notification, actors: dict[str, User]) -> dict:
    actor = actors.get(doc.actorId) if doc.actorId else None
    return {
        "id": str(doc.id), "type": doc.type, "text": doc.text, "read": doc.read,
        "actor": None if actor is None else {"id": actor.id, "name": actor.name, "avatarUrl": actor.avatarUrl},
        "listId": doc.listId, "itemId": doc.itemId, "groupId": doc.groupId,
        "link": link_for(doc), "createdAt": _format_time(doc.createdAt),
    }


async def _actors_of(docs: list[Notification]) -> dict[str, User]:
    ids = list({doc.actorId for doc in docs if doc.actorId})
    if not ids:
        return {}
    return {user.id: user for user in await User.find({"_id": {"$in": ids}}).to_list()}


async def find_notifications(user_id: str, page: int, per_page: int) -> tuple[list[dict], int]:
    """One page of the user's notifications, newest first, and how many they have in all.
    A deleted actor shows as actor null."""
    total = await Notification.find(Notification.userId == user_id).count()
    docs = await (Notification.find(Notification.userId == user_id)
                  .sort([("createdAt", -1), ("_id", -1)])
                  .skip((page - 1) * per_page).limit(per_page).to_list())
    actors = await _actors_of(docs)
    return [_notification_to_api(doc, actors) for doc in docs], total


async def count_unread_notifications(user_id: str) -> int:
    return await Notification.find(Notification.userId == user_id, Notification.read == False).count()  # noqa: E712


async def mark_notification_read(user_id: str, notification_id: str) -> dict | None:
    """Mark one of the user's notifications read and return it. None if it is not theirs (or
    does not exist). Marking it again changes nothing."""
    doc = await Notification.find_one({"_id": PydanticObjectId(notification_id), "userId": user_id})
    if doc is None:
        return None
    if not doc.read:
        await Notification.get_motor_collection().update_one({"_id": doc.id}, {"$set": {"read": True}})
        doc.read = True
    return _notification_to_api(doc, await _actors_of([doc]))


async def mark_all_notifications_read(user_id: str) -> int:
    """Mark all the user's unread notifications read. Returns how many changed."""
    outcome = await Notification.get_motor_collection().update_many(
        {"userId": user_id, "read": False}, {"$set": {"read": True}})
    return outcome.modified_count


# --- Today's tasks -----------------------------------------------------------

async def todays_tasks(user_id: str, day: str) -> list[dict]:
    """The user's undone tasks for `day` ("YYYY-MM-DD", Baku): every item of their own lists, and
    items of other lists assigned to them, that is due that day or repeats daily.

    Due-that-day first, then daily ones (a daily item due that day counts as due). Within each
    group: the user's own lists in dashboard order, then other lists oldest first, items in order.
    """
    found = await TodoList.find({"$or": [{"ownerId": user_id}, {"items.assignees": user_id}]}).to_list()
    found.sort(key=lambda doc: (doc.ownerId != user_id, doc.position if doc.ownerId == user_id else 0,
                                doc.createdAt, doc.id))
    due, daily = [], []
    for doc in found:
        for item in sorted(doc.items, key=lambda item: item.position):
            if item.done or (doc.ownerId != user_id and user_id not in item.assignees):
                continue
            task = {"listId": doc.id, "listTitle": doc.title, "itemId": item.id, "text": item.text,
                    "dueDate": item.dueDate, "repeatDaily": item.repeatDaily}
            if item.dueDate == day:
                due.append(task)
            elif item.repeatDaily:
                daily.append(task)
    return due + daily


# --- Users -------------------------------------------------------------------

async def get_people(user_ids: list[str]) -> list[dict]:
    """Public facts about these users for leaderboards: id, name, avatarUrl and the saved streak
    fields. Unknown IDs are left out."""
    found = await User.find({"_id": {"$in": user_ids}}).to_list()
    return [{"id": doc.id, "name": doc.name, "avatarUrl": doc.avatarUrl,
             "currentStreak": doc.currentStreak, "longestStreak": doc.longestStreak,
             "lastStreakDate": doc.lastStreakDate} for doc in found]


def _own_user_to_api(doc: User) -> dict:
    """The signed-in user's own account, for GET /auth/me.

    googleSub and googleRefreshToken are never returned, not even to the user. calendarConnected is
    true while a refresh token is stored that Google has not refused.
    """
    return {
        "id": doc.id, "name": doc.name, "email": doc.email, "role": doc.role,
        "avatarUrl": doc.avatarUrl, "bio": doc.bio, "socialLinks": doc.socialLinks,
        "emailOptOut": doc.emailOptOut, "googleReconnectNeeded": doc.googleReconnectNeeded,
        "calendarConnected": bool(doc.googleRefreshToken) and not doc.googleReconnectNeeded,
        "currentStreak": doc.currentStreak, "longestStreak": doc.longestStreak,
        "createdAt": _format_time(doc.createdAt),
    }


async def get_user(user_id: str) -> dict | None:
    doc = await User.get(user_id)
    return None if doc is None else _own_user_to_api(doc)


async def save_google_user(google_sub: str, email: str, name: str, avatar_url: str | None) -> dict:
    """Create or update the user who just signed in with Google, and return their account.

    Found by googleSub first; else an existing account with the same email that never used Google
    is linked; else a new user is made (ID user_<hex>, see app/models/user.py). Name and avatar come
    from Google every time. Sign-in never changes the Calendar refresh token or the reconnect flag:
    those belong to Connect Google Calendar (save_calendar_token, clear_calendar_token).
    """
    doc = await User.find_one({"googleSub": google_sub})
    if doc is None:
        doc = await User.find_one({"email": email, "googleSub": None})

    if doc is None:
        doc = User(name=name, email=email, googleSub=google_sub, avatarUrl=avatar_url)
        await doc.insert()
        return _own_user_to_api(doc)

    await User.get_motor_collection().update_one({"_id": doc.id}, {"$set": {
        "googleSub": google_sub, "name": name, "email": email, "avatarUrl": avatar_url, "updatedAt": utcnow()}})
    return await get_user(doc.id)


async def emails_of(user_ids: list[str]) -> list[str]:
    """The email addresses of these users, in the same order; unknown IDs are left out. Only for
    sending things to them through Google (meeting invitations): never return them from the API."""
    found = {doc.id: doc.email for doc in await User.find({"_id": {"$in": list(user_ids)}}).to_list()}
    return [found[user_id] for user_id in user_ids if user_id in found]


async def email_recipient(user_id: str) -> dict | None:
    """{email, name, emailOptOut} of a user, for app/emails.py only. None if the user does not exist."""
    doc = await User.get(user_id)
    return None if doc is None else {"email": doc.email, "name": doc.name, "emailOptOut": doc.emailOptOut}


async def get_google_account(user_id: str) -> dict | None:
    """The user's stored Google refresh token and reconnect flag, for app/google_api.py only.
    Secret: never return it from the API and never log it. None if the user does not exist."""
    doc = await User.get(user_id)
    if doc is None:
        return None
    return {"refreshToken": doc.googleRefreshToken, "reconnectNeeded": doc.googleReconnectNeeded}


async def google_sub_of(user_id: str) -> str | None:
    """The user's Google account ID, to check that Connect Google Calendar used the same account."""
    doc = await User.get(user_id)
    return None if doc is None else doc.googleSub


async def save_calendar_token(user_id: str, refresh_token: str) -> None:
    """The user connected Google Calendar: store the new refresh token (secret) and clear the
    reconnect flag."""
    await User.get_motor_collection().update_one({"_id": user_id}, {"$set": {
        "googleRefreshToken": refresh_token, "googleReconnectNeeded": False, "updatedAt": utcnow()}})


async def clear_calendar_token(user_id: str) -> str | None:
    """The user disconnected Google Calendar: forget the refresh token and return it (to revoke it
    at Google), or None if none was stored."""
    doc = await User.get_motor_collection().find_one_and_update(
        {"_id": user_id},
        {"$set": {"googleRefreshToken": None, "googleReconnectNeeded": False, "updatedAt": utcnow()}})
    return None if doc is None else doc.get("googleRefreshToken")


async def set_google_reconnect_needed(user_id: str, refresh_token: str) -> None:
    """Google refused this refresh token: ask the user to connect Google Calendar again. Only if it is
    still the stored token, so a new connect that happened meanwhile is not undone."""
    await User.get_motor_collection().update_one(
        {"_id": user_id, "googleRefreshToken": refresh_token},
        {"$set": {"googleReconnectNeeded": True, "updatedAt": utcnow()}})


# --- Profiles ----------------------------------------------------------------

def person_to_api(doc: User | None) -> dict | None:
    """The few public facts shown next to someone's name: id, name and avatar. None for a deleted
    user. Never their email or Google tokens."""
    return None if doc is None else {"id": doc.id, "name": doc.name, "avatarUrl": doc.avatarUrl}


async def people_by_id(user_ids) -> dict[str, dict]:
    """{user ID: person_to_api(...)} for these IDs, in one query. Unknown IDs are left out."""
    ids = list({user_id for user_id in user_ids if user_id})
    if not ids:
        return {}
    return {doc.id: person_to_api(doc) for doc in await User.find({"_id": {"$in": ids}}).to_list()}


async def user_exists(user_id: str) -> bool:
    return await User.find_one({"_id": user_id}) is not None


async def follow_statuses(viewer_id: str, user_ids: list[str]) -> dict[str, str]:
    """{user ID: "pending" | "following"} for the people in user_ids the viewer asked to follow.
    Missing IDs mean "none"."""
    found = await Follow.find({"followerId": viewer_id, "followingId": {"$in": user_ids}}).to_list()
    return {follow.followingId: "following" if follow.status == "accepted" else "pending" for follow in found}


async def get_profile(user_id: str, viewer_id: str) -> dict | None:
    """A user's public profile as viewer_id sees it, or None if there is no such user.

    followStatus is the viewer's follow of this user: none, pending or following.
    """
    doc = await User.get(user_id)
    if doc is None:
        return None
    statuses = await follow_statuses(viewer_id, [user_id])
    return {
        **person_to_api(doc), "bio": doc.bio, "socialLinks": doc.socialLinks,
        "followerCount": await Follow.find({"followingId": user_id, "status": "accepted"}).count(),
        "followingCount": await Follow.find({"followerId": user_id, "status": "accepted"}).count(),
        "followStatus": statuses.get(user_id, "none"),
        "isMe": user_id == viewer_id,
    }


async def public_lists_of(user_id: str, limit: int) -> list[dict]:
    """The user's Public lists in their dashboard order, at most `limit`."""
    found = await (TodoList.find({"ownerId": user_id, "visibility": "public"})
                   .sort("+position", "+createdAt", "+_id").limit(limit).to_list())
    return [_to_api(doc) for doc in found]


async def search_users(text: str, viewer_id: str, limit: int) -> list[dict]:
    """People whose name contains `text` (any case), by name, at most `limit`, without the viewer.
    Each with the viewer's followStatus."""
    found = await (User.find({"name": {"$regex": re.escape(text), "$options": "i"}, "_id": {"$ne": viewer_id}})
                   .sort("+name", "+_id").limit(limit).to_list())
    statuses = await follow_statuses(viewer_id, [doc.id for doc in found])
    return [{**person_to_api(doc), "followStatus": statuses.get(doc.id, "none")} for doc in found]


async def update_profile(user_id: str, fields: dict) -> dict:
    """Save the fields from check_profile_body (bio, socialLinks, emailOptOut) and return the
    user's own account."""
    await User.get_motor_collection().update_one({"_id": user_id},
                                                 {"$set": {**fields, "updatedAt": utcnow()}})
    return await get_user(user_id)


# --- Follows -----------------------------------------------------------------

async def get_follow_status(follower_id: str, following_id: str) -> str:
    """none, pending or following."""
    return (await follow_statuses(follower_id, [following_id])).get(following_id, "none")


async def create_follow_request(follower_id: str, following_id: str) -> bool:
    """Save a pending request. False if one (pending or accepted) already exists; the unique index
    on (followerId, followingId) keeps two requests sent at once from making two."""
    try:
        await Follow(followerId=follower_id, followingId=following_id).insert()
    except DuplicateKeyError:
        return False
    return True


async def delete_follow(follower_id: str, following_id: str) -> bool:
    """Cancel a pending request or unfollow. False if there was nothing to delete."""
    outcome = await Follow.get_motor_collection().delete_one(
        {"followerId": follower_id, "followingId": following_id})
    return outcome.deleted_count == 1


async def accept_follow_request(follower_id: str, user_id: str) -> bool:
    """Accept follower_id's pending request to user_id. False if there is no pending request."""
    outcome = await Follow.get_motor_collection().update_one(
        {"followerId": follower_id, "followingId": user_id, "status": "pending"},
        {"$set": {"status": "accepted", "acceptedAt": utcnow()}})
    return outcome.modified_count == 1


async def decline_follow_request(follower_id: str, user_id: str) -> bool:
    """Delete follower_id's pending request to user_id (they may ask again). False if none."""
    outcome = await Follow.get_motor_collection().delete_one(
        {"followerId": follower_id, "followingId": user_id, "status": "pending"})
    return outcome.deleted_count == 1


async def _people_from_follows(follows: list[Follow], id_field: str, time_field: str) -> list[dict]:
    """Each follow's person (from id_field) with `since` (time_field, or createdAt if unset).
    Follows of deleted users are left out."""
    people = await people_by_id(getattr(follow, id_field) for follow in follows)
    return [{**people[getattr(follow, id_field)],
             "since": _format_time(getattr(follow, time_field) or follow.createdAt)}
            for follow in follows if getattr(follow, id_field) in people]


async def pending_follow_requests(user_id: str) -> list[dict]:
    """People waiting for user_id to accept them, newest request first; `since` is when they asked."""
    found = await Follow.find({"followingId": user_id, "status": "pending"}).sort("-createdAt", "-_id").to_list()
    return await _people_from_follows(found, "followerId", "createdAt")


async def followers_of(user_id: str) -> list[dict]:
    """The people who follow user_id (accepted), newest first; `since` is when it was accepted."""
    found = await Follow.find({"followingId": user_id, "status": "accepted"}).sort("-acceptedAt", "-_id").to_list()
    return await _people_from_follows(found, "followerId", "acceptedAt")


async def following_of(user_id: str) -> list[dict]:
    """The people user_id follows (accepted), newest first."""
    found = await Follow.find({"followerId": user_id, "status": "accepted"}).sort("-acceptedAt", "-_id").to_list()
    return await _people_from_follows(found, "followingId", "acceptedAt")


# --- Friends feed ------------------------------------------------------------

async def find_feed(user_id: str, page: int, per_page: int) -> tuple[list[dict], int]:
    """One page of the Public and Network lists of the people user_id follows (accepted), most
    recently updated first, each with its owner; and how many there are in all."""
    query = {"ownerId": {"$in": await following_ids(user_id)}, "visibility": {"$in": ["public", "network"]}}
    total = await TodoList.find(query).count()
    docs = await (TodoList.find(query).sort("-updatedAt", "-_id")
                  .skip((page - 1) * per_page).limit(per_page).to_list())
    owners = await people_by_id(doc.ownerId for doc in docs)
    return [{**_to_api(doc), "owner": owners.get(doc.ownerId)} for doc in docs], total


# --- Comments ----------------------------------------------------------------

def _comment_to_api(doc: Comment, authors: dict[str, dict]) -> dict:
    """A comment with its author (null if the account was deleted)."""
    return {"id": str(doc.id), "listId": doc.listId, "itemId": doc.itemId, "text": doc.text,
            "author": authors.get(doc.authorId), "createdAt": _format_time(doc.createdAt)}


async def find_comments(list_id: str) -> list[dict]:
    """The list's comments, oldest first."""
    docs = await Comment.find({"listId": list_id}).sort("+createdAt", "+_id").to_list()
    authors = await people_by_id(doc.authorId for doc in docs)
    return [_comment_to_api(doc, authors) for doc in docs]


async def add_comment(list_id: str, author_id: str, text: str, item_id: str | None) -> dict:
    doc = Comment(listId=list_id, itemId=item_id, authorId=author_id, text=text)
    await doc.insert()
    return _comment_to_api(doc, await people_by_id([author_id]))


async def get_comment(list_id: str, comment_id: str) -> dict | None:
    """The comment if it is on this list, else None. Returns authorId too, for permission checks."""
    doc = await Comment.find_one({"_id": PydanticObjectId(comment_id), "listId": list_id})
    if doc is None:
        return None
    return {**_comment_to_api(doc, await people_by_id([doc.authorId])), "authorId": doc.authorId}


async def delete_comment(comment_id: str) -> None:
    await Comment.get_motor_collection().delete_one({"_id": PydanticObjectId(comment_id)})


# --- Reactions ---------------------------------------------------------------

async def add_reaction(list_id: str, item_id: str | None, user_id: str, emoji: str) -> bool:
    """Save the user's emoji on the list (item_id None) or on one of its items. False if they had
    already added it; the unique index keeps two requests sent at once from saving it twice."""
    try:
        await Reaction(listId=list_id, itemId=item_id, userId=user_id, emoji=emoji).insert()
    except DuplicateKeyError:
        return False
    return True


async def remove_reaction(list_id: str, item_id: str | None, user_id: str, emoji: str) -> bool:
    """False if the user had not added it."""
    outcome = await Reaction.get_motor_collection().delete_one(
        {"listId": list_id, "itemId": item_id, "userId": user_id, "emoji": emoji})
    return outcome.deleted_count == 1


async def reaction_counts(list_id: str, viewer_id: str, list_emojis: tuple[str, ...],
                          item_emojis: tuple[str, ...]) -> dict:
    """{"list": [...], "items": {itemId: [...]}} where each [...] is [{emoji, count, reacted}] for
    the emojis used at least once, in the order of list_emojis (the list) or item_emojis (its tasks).
    Emojis not in that tuple are left out. reacted: the viewer added it."""
    counts: dict[str | None, dict[str, list]] = {}
    for doc in await Reaction.find({"listId": list_id}).to_list():
        entry = counts.setdefault(doc.itemId, {}).setdefault(doc.emoji, [0, False])
        entry[0] += 1
        entry[1] = entry[1] or doc.userId == viewer_id

    def summary(target: dict[str, list], emoji_order: tuple[str, ...]) -> list[dict]:
        return [{"emoji": emoji, "count": target[emoji][0], "reacted": target[emoji][1]}
                for emoji in emoji_order if emoji in target]

    items = {item_id: summary(target, item_emojis) for item_id, target in counts.items() if item_id is not None}
    return {"list": summary(counts.get(None, {}), list_emojis),
            "items": {item_id: found for item_id, found in items.items() if found}}


# --- Nudges ------------------------------------------------------------------

async def nudged_item_ids(from_id: str, list_id: str, day: str) -> set[str]:
    """The items of this list from_id has already nudged about on `day` (Baku)."""
    found = await Nudge.find({"fromId": from_id, "listId": list_id, "day": day}).to_list()
    return {nudge.itemId for nudge in found}


async def save_nudge(from_id: str, to_id: str, list_id: str, item_id: str, day: str,
                     emoji: str | None = None) -> bool:
    """Save a nudge. False if from_id already nudged about this item on `day`."""
    try:
        await Nudge(fromId=from_id, toId=to_id, listId=list_id, itemId=item_id, day=day, emoji=emoji).insert()
    except DuplicateKeyError:
        return False
    return True


# --- Groups ------------------------------------------------------------------

def _group_to_api(doc: Group, viewer_id: str) -> dict:
    return {"id": str(doc.id), "name": doc.name, "leaderId": doc.leaderId, "memberIds": doc.memberIds,
            "memberCount": len(doc.memberIds), "isLeader": doc.leaderId == viewer_id,
            "createdAt": _format_time(doc.createdAt)}


async def accepted_followers_among(user_id: str, candidate_ids: list[str]) -> set[str]:
    """Which of candidate_ids follow user_id (accepted)."""
    found = await Follow.find({"followingId": user_id, "followerId": {"$in": candidate_ids},
                               "status": "accepted"}).to_list()
    return {follow.followerId for follow in found}


async def create_group(leader_id: str, name: str, member_ids: list[str]) -> dict:
    """Save a group. memberIds always holds the leader, first."""
    doc = Group(name=name, leaderId=leader_id,
                memberIds=[leader_id, *[member for member in member_ids if member != leader_id]])
    await doc.insert()
    return _group_to_api(doc, leader_id)


async def find_groups_of(user_id: str) -> list[dict]:
    """The groups the user leads or belongs to, oldest first."""
    found = await (Group.find({"$or": [{"leaderId": user_id}, {"memberIds": user_id}]})
                   .sort("+createdAt", "+_id").to_list())
    return [_group_to_api(doc, user_id) for doc in found]


async def get_group(group_id: str, viewer_id: str) -> dict | None:
    doc = await Group.get(PydanticObjectId(group_id))
    return None if doc is None else _group_to_api(doc, viewer_id)


async def group_details(group: dict, viewer_id: str) -> dict:
    """The group (from get_group) with its members (the leader first) and its lists."""
    people = await people_by_id(group["memberIds"])
    members = [{**people[member], "isLeader": member == group["leaderId"]}
               for member in group["memberIds"] if member in people]
    lists = await (TodoList.find({"groupId": PydanticObjectId(group["id"]), "visibility": "group"})
                   .sort("+createdAt", "+_id").to_list())
    return {**group, "members": members, "lists": [_to_api(doc) for doc in lists]}


async def update_group(group_id: str, name: str | None, add_ids: list[str], remove_ids: list[str]) -> None:
    """Rename the group and add or remove members (the leader is never removed)."""
    doc = await Group.get(PydanticObjectId(group_id))
    if name is not None:
        doc.name = name
    members = [member for member in doc.memberIds if member == doc.leaderId or member not in remove_ids]
    members += [member for member in add_ids if member not in members]
    doc.memberIds = members
    await doc.save()
    if remove_ids:  # people who left are no longer assigned to the group's tasks
        for lst in await TodoList.find({"groupId": doc.id}).to_list():
            for item in lst.items:
                item.assignees = [member for member in item.assignees if member not in remove_ids]
            await lst.save()


async def delete_group(group_id: str) -> int:
    """Delete the group. Its lists stay with their owners as Personal lists. Returns how many."""
    outcome = await TodoList.get_motor_collection().update_many(
        {"groupId": PydanticObjectId(group_id)},
        {"$set": {"visibility": "personal", "groupId": None, "updatedAt": utcnow()}})
    await Group.get_motor_collection().delete_one({"_id": PydanticObjectId(group_id)})
    return outcome.modified_count


# --- My tasks ----------------------------------------------------------------

async def my_tasks(user_id: str) -> list[dict]:
    """The user's undone tasks: every item of their own lists, and items of group lists of groups
    they are in that are assigned to them. Sorted by dueDate (tasks without one last), then list
    and position. Each task has its list's title and, for group lists, the group's name."""
    group_ids = [group.id for group in await Group.find({"$or": [{"leaderId": user_id},
                                                                 {"memberIds": user_id}]}).to_list()]
    found = await TodoList.find({"$or": [
        {"ownerId": user_id},
        {"visibility": "group", "groupId": {"$in": group_ids}, "items.assignees": user_id},
    ]}).to_list()
    groups = await Group.find({"_id": {"$in": [doc.groupId for doc in found if doc.groupId]}}).to_list()
    names = {str(group.id): group.name for group in groups}
    tasks = []
    for doc in found:
        group_id = str(doc.groupId) if doc.visibility == "group" and doc.groupId else None
        for item in doc.items:
            if item.done or (doc.ownerId != user_id and user_id not in item.assignees):
                continue
            tasks.append({"listId": doc.id, "listTitle": doc.title, "groupId": group_id,
                          "groupName": names.get(group_id) if group_id else None,
                          "itemId": item.id, "text": item.text, "dueDate": item.dueDate,
                          "repeatDaily": item.repeatDaily, "assignees": item.assignees if group_id else [],
                          "_order": (item.dueDate is None, item.dueDate or "", doc.ownerId != user_id,
                                     doc.position if doc.ownerId == user_id else 0, doc.createdAt, doc.id,
                                     item.position)})
    tasks.sort(key=lambda task: task["_order"])
    for task in tasks:
        del task["_order"]
    return tasks
