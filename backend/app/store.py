"""Data access for lists, on MongoDB through the Beanie models.

The endpoints only talk to these functions, and they get back plain dicts that
look exactly like the API JSON (docs/API.md, section 7). Every function is async.
"""
from datetime import datetime, timezone

from app.mock_data import USERS, seed_lists
from app.models import ActivityEvent, Counter, Item, TodoList, User, next_item_ids, next_list_id
from app.models.activity import ActivityType
from app.models.base import utcnow

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
API_ITEM_FIELDS = ("id", "text", "done", "dueDate", "repeatDaily")


# --- Seed data ---------------------------------------------------------------

async def reset() -> None:
    """Empty users, lists, counters and activity events, then load the seed data. Used by the tests."""
    for model in (User, TodoList, Counter, ActivityEvent):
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
    """The list as the API shows it. Internal fields (groupId, position, missedOn, ...) stay hidden."""
    return {
        "id": doc.id, "ownerId": doc.ownerId, "title": doc.title,
        "description": doc.description, "visibility": doc.visibility,
        "items": [{field: getattr(item, field) for field in API_ITEM_FIELDS} for item in doc.items],
        "createdAt": _format_time(doc.createdAt), "updatedAt": _format_time(doc.updatedAt),
    }


async def _build_items(sent: list[dict], old: list[Item]) -> list[Item]:
    """Turn the validated items into Item documents.

    An item whose id belongs to this list keeps that id (and its hidden fields such as
    missedOn). Items without an id, with an id this list does not have, or repeating an
    id already used in this request get a new server-made id.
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


async def _log_item_changes(doc: TodoList, old: list[Item]) -> None:
    """task_created for each new item, task_completed for each kept item that went from not done to done.

    The events belong to the list's owner. A new item that is already done counts as created only.
    """
    old_by_id = {item.id: item for item in old}
    for item in doc.items:
        before = old_by_id.get(item.id)
        if before is None:
            await log_activity(doc.ownerId, "task_created", doc.id, item.id)
        elif item.done and not before.done:
            await log_activity(doc.ownerId, "task_completed", doc.id, item.id)


# --- Lists -------------------------------------------------------------------

async def find_lists(owner_id: str | None = None, visibility: str | None = None) -> list[dict]:
    """Lists matching the filters, oldest first. owner_id=None means every owner."""
    query = {}
    if owner_id is not None:
        query["ownerId"] = owner_id
    if visibility is not None:
        query["visibility"] = visibility
    found = await TodoList.find(query).sort("+createdAt", "+_id").to_list()
    return [_to_api(doc) for doc in found]


async def get_list(list_id: str) -> dict | None:
    doc = await TodoList.get(list_id)
    return None if doc is None else _to_api(doc)


async def create_list(owner_id: str, fields: dict) -> dict:
    """Save a new list. `fields` holds title, description, visibility and items."""
    now = utcnow()
    doc = TodoList(id=await next_list_id(), ownerId=owner_id, title=fields["title"],
                   description=fields["description"], visibility=fields["visibility"],
                   items=await _build_items(fields["items"], old=[]),
                   createdAt=now, updatedAt=now)
    await doc.insert()
    await _log_item_changes(doc, old=[])
    return _to_api(doc)


async def replace_list(list_id: str, fields: dict) -> dict:
    """Replace a list's fields. id, ownerId and createdAt never change."""
    doc = await TodoList.get(list_id)
    old_items = doc.items
    doc.title = fields["title"]
    doc.description = fields["description"]
    doc.visibility = fields["visibility"]
    doc.items = await _build_items(fields["items"], old=old_items)
    doc.updatedAt = utcnow()
    await doc.save()
    await _log_item_changes(doc, old=old_items)
    return _to_api(doc)


async def delete_list(list_id: str) -> None:
    await TodoList.find({"_id": list_id}).delete()


async def count_public(owner_id: str, exclude_id: str | None = None) -> int:
    """How many Public lists this owner has, not counting exclude_id."""
    query = {"ownerId": owner_id, "visibility": "public"}
    if exclude_id is not None:
        query["_id"] = {"$ne": exclude_id}
    return await TodoList.find(query).count()


async def count_lists() -> int:
    return await TodoList.count()


# --- Users -------------------------------------------------------------------

def _own_user_to_api(doc: User) -> dict:
    """The signed-in user's own account, for GET /auth/me.

    googleSub and googleRefreshToken are never returned, not even to the user.
    """
    return {
        "id": doc.id, "name": doc.name, "email": doc.email, "role": doc.role,
        "avatarUrl": doc.avatarUrl, "bio": doc.bio, "socialLinks": doc.socialLinks,
        "emailOptOut": doc.emailOptOut, "googleReconnectNeeded": doc.googleReconnectNeeded,
        "currentStreak": doc.currentStreak, "longestStreak": doc.longestStreak,
        "createdAt": _format_time(doc.createdAt),
    }


async def get_user(user_id: str) -> dict | None:
    doc = await User.get(user_id)
    return None if doc is None else _own_user_to_api(doc)


async def save_google_user(google_sub: str, email: str, name: str, avatar_url: str | None,
                           refresh_token: str | None) -> dict:
    """Create or update the user who just signed in with Google, and return their account.

    Found by googleSub first; else an existing account with the same email that never used Google
    is linked; else a new user is made (ID user_<hex>, see app/models/user.py). Name and avatar come
    from Google every time. The refresh token is replaced only when Google sends a new one.
    """
    doc = await User.find_one({"googleSub": google_sub})
    if doc is None:
        doc = await User.find_one({"email": email, "googleSub": None})

    if doc is None:
        doc = User(name=name, email=email, googleSub=google_sub, avatarUrl=avatar_url,
                   googleRefreshToken=refresh_token)
        await doc.insert()
        return _own_user_to_api(doc)

    doc.googleSub = google_sub
    doc.name = name
    doc.email = email
    doc.avatarUrl = avatar_url
    if refresh_token:
        doc.googleRefreshToken = refresh_token
    doc.googleReconnectNeeded = False  # they just gave consent again
    doc.updatedAt = utcnow()
    await doc.save()
    return _own_user_to_api(doc)
