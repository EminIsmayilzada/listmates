"""Who can see a list? Every endpoint that shows a list, or something on it, asks can_view()."""
from app import store


def is_admin(user: dict) -> bool:
    return user["role"] == "admin"


async def can_view(viewer: dict, lst: dict) -> bool:
    """Can this user see this list (a dict from app/store.py)? Anything not allowed below is hidden."""
    if lst["ownerId"] == viewer["id"] or is_admin(viewer):
        return True
    if lst["visibility"] == "public":
        return True
    if lst["visibility"] == "network":
        return await store.is_accepted_follower(viewer["id"], lst["ownerId"])
    if lst["visibility"] == "group" and lst["groupId"] is not None:
        return await store.is_group_member(viewer["id"], lst["groupId"])
    return False
