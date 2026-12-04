"""Nudges (issue #10): an accepted follower pokes a friend about a daily task they missed.

A task can be nudged about when its missedOn has yesterday or today (Baku), and each person can
nudge about it once a day.
"""
from datetime import timedelta

from app import dates, store


def nudge_days() -> set[str]:
    """Today and yesterday in Baku, as "YYYY-MM-DD"."""
    today = dates.today_in_baku()
    return {today.isoformat(), (today - timedelta(days=1)).isoformat()}


def recently_missed(item: dict) -> bool:
    return bool(nudge_days() & set(item.get("missedOn", [])))


async def with_nudge_flags(viewer: dict, lst: dict) -> dict:
    """For someone else's list: a copy where each item has canNudge, whether the viewer may nudge the
    owner about it now. Only an accepted follower of the owner can, and only once a day per task.

    The owner's own list comes back unchanged (they can't nudge themselves), so it looks the same
    as in the list endpoints' other responses.
    """
    if viewer["id"] == lst["ownerId"]:
        return lst
    allowed = await store.is_accepted_follower(viewer["id"], lst["ownerId"])
    nudged = (await store.nudged_item_ids(viewer["id"], lst["id"], dates.today_in_baku().isoformat())
              if allowed else set())
    items = [{**item, "canNudge": allowed and recently_missed(item) and item["id"] not in nudged}
             for item in lst["items"]]
    return {**lst, "items": items}
