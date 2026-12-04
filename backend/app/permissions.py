"""Is this user allowed? Ownership and role rules (docs/API.md, section 4)."""
from app import store
from app.envelope import forbidden, list_not_found
from app.visibility import can_view, is_admin


async def get_viewable_list(user: dict, list_id: str) -> dict:
    """Return the list if the user can see it (app/visibility.py).

    A list they cannot see answers 404, exactly like a missing list, so nobody can
    find out which IDs exist ("Our choice: 404 instead of 403" in docs/API.md).
    """
    found = await store.get_list(list_id)
    if found is None or not await can_view(user, found):
        raise list_not_found(list_id)
    return found


async def get_editable_list(user: dict, list_id: str) -> dict:
    """Return the list to its owner or an admin. 403 if the user can only see it, 404 if they cannot."""
    found = await get_viewable_list(user, list_id)
    if found["ownerId"] != user["id"] and not is_admin(user):
        raise forbidden("Only the owner of the list can change or delete it.")
    return found


async def get_owned_list(user: dict, list_id: str) -> dict:
    """Return the list only to its owner. Anyone else who can see it, even an admin, gets 403."""
    found = await get_viewable_list(user, list_id)
    if found["ownerId"] != user["id"]:
        raise forbidden("Only the owner of the list can do this.")
    return found


def owner_filter_for(user: dict, requested_owner: str | None) -> str | None:
    """Whose lists GET /lists may return. None means every owner (admin only)."""
    if is_admin(user):
        return requested_owner
    if requested_owner is None or requested_owner == user["id"]:
        return user["id"]
    raise forbidden("Only administrators can filter lists by owner.")


async def get_social_list(user: dict, list_id: str) -> dict:
    """Return a list the user may comment on or react to: one they can see (else 404), and not
    someone else's Personal list (403; only an admin can see one of those)."""
    found = await get_viewable_list(user, list_id)
    if found["visibility"] == "personal" and found["ownerId"] != user["id"]:
        raise forbidden("Personal lists can't get comments or reactions from other people.")
    return found


async def is_group_editor(user: dict, lst: dict) -> bool:
    """Is the user a member of the group of this group list? (Not the owner's own check.)"""
    return (lst["visibility"] == "group" and lst["groupId"] is not None
            and await store.is_group_member(user["id"], lst["groupId"]))


async def get_list_for_editing(user: dict, list_id: str, allow_admin: bool = True) -> dict:
    """Return the list to someone who may change its tasks and notes: its owner, an admin (if
    allow_admin), or, for a group list, any member of the group. 403 if the user can only see it."""
    found = await get_viewable_list(user, list_id)
    if found["ownerId"] == user["id"] or (allow_admin and is_admin(user)) or await is_group_editor(user, found):
        return found
    raise forbidden("Only the owner of the list can change it.")
