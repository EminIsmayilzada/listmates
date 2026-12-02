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
