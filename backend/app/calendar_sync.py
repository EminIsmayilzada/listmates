"""Google Calendar sync for tasks with a due date (issue #14).

A task with a dueDate gets an all-day event in its list owner's primary Google Calendar. Group
lists too, but only in the owner's calendar. The event's ID is saved on the task
(Item.calendarEventId, never shown in the API).

The routes that change tasks (create, replace and delete a list) call sync_list_events() through
FastAPI BackgroundTasks after the list is saved, so Google can never break or slow down saving:
- a new dueDate creates the event; a changed dueDate or text updates it;
- a removed dueDate, a deleted task or a deleted list deletes it;
- done tasks keep their event.
Owners who have not connected Google Calendar (no refresh token) are skipped before any HTTP call.
When someone connects it, sync_owner_lists() brings all their lists in at once. Errors are logged
with the list ID, item ID and error type only.
"""
import asyncio
import logging
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import quote

from app import google_api, store
from app.config import settings

logger = logging.getLogger("listmates")

EVENTS_URL = google_api.CALENDAR_EVENTS_URL

# One sync at a time per list. Two quick edits each start a sync; the second must see the event ID
# the first one saved, or the task would get two events. (Per process: enough for one replica.)
_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def event_url(event_id: str) -> str:
    return f"{EVENTS_URL}/{quote(event_id, safe='')}"


def event_body(item: dict, title: str, list_id: str) -> dict:
    """An all-day event on the task's due date (Google's end date is the day after, exclusive)."""
    day = date.fromisoformat(item["dueDate"])
    link = f"{settings.FRONTEND_URL.rstrip('/')}/lists/{list_id}"
    return {
        "summary": item["text"],
        "description": f"From your ListMates list '{title}': {link}",
        "start": {"date": day.isoformat()},
        "end": {"date": (day + timedelta(days=1)).isoformat()},
        "transparency": "transparent",  # a reminder, so it does not mark the day as busy
    }


def _needs_sync(old: dict | None, new: dict) -> bool:
    """Does this task's event have to be created, changed or deleted? (`old` is None for a new task.)"""
    if old is None:
        return new["dueDate"] is not None
    if old["dueDate"] != new["dueDate"]:
        return True
    return new["dueDate"] is not None and old["text"] != new["text"]


async def sync_list_events(list_id: str, old_items: list[dict], new_items: list[dict], owner_id: str) -> None:
    """Bring the owner's calendar in line with a change of the list's tasks. Never raises.

    old_items: the tasks before the change, with their calendarEventId (store.list_for_calendar);
    [] for a new list. new_items: the tasks after it (as the API returns them); [] for a deleted list.
    """
    try:
        await _sync(list_id, old_items, new_items, owner_id)
    except google_api.GoogleNotConnected:
        return  # the owner never connected Google: nothing to do
    except google_api.GoogleReconnectNeeded:
        logger.info("Calendar sync for %s skipped: the owner must connect Google Calendar again", list_id)
    except Exception as error:  # a background task must never raise
        logger.warning("Calendar sync for %s failed (%s)", list_id, type(error).__name__)


async def _sync(list_id: str, old_items: list[dict], new_items: list[dict], owner_id: str) -> None:
    old_by_id = {item["id"]: item for item in old_items}
    new_ids = {item["id"] for item in new_items}
    removed = [item for item in old_items if item["id"] not in new_ids and item.get("calendarEventId")]
    changed = [item for item in new_items if _needs_sync(old_by_id.get(item["id"]), item)]
    if not removed and not changed:
        return

    # Fails here, before any event call, when the owner has no Google or must reconnect.
    await google_api.get_access_token(owner_id)

    async with _locks[list_id]:
        for item in removed:
            await _for_item(list_id, item["id"], _delete_event(owner_id, item["calendarEventId"]))

        current = await store.list_for_calendar(list_id)
        if current is None:  # the list was deleted meanwhile; its own sync deletes the events
            return
        # Fresh event IDs: an earlier sync of this list may have saved one after old_items was read.
        event_ids = {item["id"]: item["calendarEventId"] for item in current["items"]}
        for item in changed:
            if item["id"] not in event_ids:  # deleted meanwhile; the later sync handles it
                continue
            await _for_item(list_id, item["id"],
                            _sync_item(owner_id, list_id, current["title"], item, event_ids[item["id"]]))


async def sync_owner_lists(owner_id: str) -> None:
    """After the user connects Google Calendar: give every task with a due date in their own lists
    its event. A task that already has one is updated, not given a second one (its dueDate or text
    may have changed while Calendar was disconnected; an event deleted in Google is made again). A
    stale event of a task whose dueDate was removed is deleted. Never raises."""
    try:
        await google_api.get_access_token(owner_id)
        for list_id in await store.owned_list_ids(owner_id):
            await _sync_whole_list(list_id, owner_id)
    except google_api.GoogleNotConnected:
        return
    except google_api.GoogleReconnectNeeded:
        logger.info("Calendar sync of %s's lists stopped: Google refused the new token", owner_id)
    except Exception as error:  # a background task must never raise
        logger.warning("Calendar sync of %s's lists failed (%s)", owner_id, type(error).__name__)


async def _sync_whole_list(list_id: str, owner_id: str) -> None:
    async with _locks[list_id]:
        current = await store.list_for_calendar(list_id)
        if current is None or current["ownerId"] != owner_id:  # deleted (or moved) meanwhile
            return
        for item in current["items"]:
            if item["dueDate"] is None and item["calendarEventId"] is None:
                continue
            await _for_item(list_id, item["id"],
                            _sync_item(owner_id, list_id, current["title"], item, item["calendarEventId"]))


async def _for_item(list_id: str, item_id: str, work) -> None:
    """Run one task's calendar call; a failure is logged and the other tasks go on."""
    try:
        await work
    except (google_api.GoogleNotConnected, google_api.GoogleReconnectNeeded):
        raise  # the whole sync stops: no other call can work either
    except Exception as error:
        logger.warning("Calendar sync for %s item %s failed (%s)", list_id, item_id, type(error).__name__)


async def _sync_item(owner_id: str, list_id: str, title: str, item: dict, event_id: str | None) -> None:
    if item["dueDate"] is None:
        if event_id is not None:
            await _delete_event(owner_id, event_id)
            await store.set_calendar_event_id(list_id, item["id"], None)
        return

    body = event_body(item, title, list_id)
    if event_id is not None:
        try:
            await google_api.request(owner_id, "PATCH", event_url(event_id), json=body)
            return
        except google_api.GoogleApiError as error:
            if error.status not in (404, 410):
                raise
            # The owner deleted the event in Google Calendar: make a new one below.

    response = await google_api.request(owner_id, "POST", EVENTS_URL, json=body)
    new_id = response.json()["id"]
    if not await store.set_calendar_event_id(list_id, item["id"], new_id):
        await _delete_event(owner_id, new_id)  # the task was deleted while the event was made


async def _delete_event(owner_id: str, event_id: str) -> None:
    """Delete the event; one that is already gone (404, 410) counts as deleted."""
    try:
        await google_api.request(owner_id, "DELETE", event_url(event_id))
    except google_api.GoogleApiError as error:
        if error.status not in (404, 410):
            raise
