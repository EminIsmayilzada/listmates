"""Groups (issue #12): a leader and some of their followers who share group lists.

Only members see a group (anyone else gets 404, like a missing group). Only the leader can rename
it, change its members or delete it. Group lists are lists with visibility "group" and the group's
groupId; every member can see and edit them.
"""
from fastapi import APIRouter, Depends, Request

from app import store
from app.auth import get_current_user
from app.envelope import forbidden, group_not_found, success, validation_error
from app.notify import notify
from app.validation import check_group_body, check_group_patch_body, check_object_id, parse_json_object

router = APIRouter(prefix="/api/v1/groups", tags=["groups"])

GROUP_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "required": ["name"], "additionalProperties": False, "properties": {
        "name": {"type": "string", "minLength": 1, "maxLength": 60},
        "memberIds": {"type": "array", "items": {"type": "string"}, "maxItems": 50,
                      "description": "People who follow you (accepted)."}}},
    "example": {"name": "SE project team", "memberIds": ["user-b"]},
}}}}

GROUP_PATCH_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "additionalProperties": False, "properties": {
        "name": {"type": "string", "minLength": 1, "maxLength": 60},
        "addMemberIds": {"type": "array", "items": {"type": "string"},
                         "description": "People who follow you (accepted)."},
        "removeMemberIds": {"type": "array", "items": {"type": "string"}}}},
    "example": {"name": "SE project team (final)", "addMemberIds": ["user-c"], "removeMemberIds": []},
}}}}


async def check_members_follow(leader_id: str, member_ids: list[str], field: str) -> None:
    """Every new member must follow the leader (accepted). 400 naming each one who doesn't."""
    others = [member for member in member_ids if member != leader_id]
    followers = await store.accepted_followers_among(leader_id, others)
    details = [{"field": f"{field}[{member_ids.index(member)}]",
                "message": f"{member} doesn't follow you, so they can't be added."}
               for member in others if member not in followers]
    if details:
        raise validation_error(details)


async def notify_added(group: dict, member_ids: list[str], leader: dict) -> None:
    for member in member_ids:
        await notify(member, "group_added", actor_id=leader["id"], group_id=group["id"],
                     text=f"{leader['name']} added you to the group '{group['name']}'.")


async def get_member_group(user: dict, group_id: str) -> dict:
    """The group if the user is in it; 404 otherwise."""
    check_object_id(group_id, "id", "Group")
    group = await store.get_group(group_id, user["id"])
    if group is None or user["id"] not in group["memberIds"]:
        raise group_not_found(group_id)
    return group


async def get_led_group(user: dict, group_id: str) -> dict:
    """The group if the user leads it; 404 if they're not in it, 403 if they're only a member."""
    group = await get_member_group(user, group_id)
    if not group["isLeader"]:
        raise forbidden("Only the group's leader can do this.")
    return group


@router.post("", status_code=201, summary="Create a group with some of your followers",
             openapi_extra=GROUP_BODY_DOCS)
async def create_group(request: Request, user: dict = Depends(get_current_user)):
    fields = check_group_body(parse_json_object(await request.body()))
    await check_members_follow(user["id"], fields["memberIds"], "memberIds")
    group = await store.create_group(user["id"], fields["name"], fields["memberIds"])
    await notify_added(group, group["memberIds"], user)  # notify() skips the leader
    return success(await store.group_details(group, user["id"]), "Group created.", status_code=201,
                   headers={"Location": f"/api/v1/groups/{group['id']}"})


@router.get("", summary="Groups you lead or belong to")
async def list_groups(user: dict = Depends(get_current_user)):
    found = await store.find_groups_of(user["id"])
    return success(found, f"You are in {len(found)} {'group' if len(found) == 1 else 'groups'}.")


@router.get("/{group_id}", summary="A group you're in: its members and lists")
async def get_group(group_id: str, user: dict = Depends(get_current_user)):
    group = await get_member_group(user, group_id)
    return success(await store.group_details(group, user["id"]), "Group found.")


@router.patch("/{group_id}", summary="Rename a group or change its members (leader only)",
              openapi_extra=GROUP_PATCH_DOCS)
async def update_group(group_id: str, request: Request, user: dict = Depends(get_current_user)):
    group = await get_led_group(user, group_id)
    fields = check_group_patch_body(parse_json_object(await request.body()))
    details = [{"field": f"removeMemberIds[{index}]", "message": "The leader can't be removed."}
               for index, member in enumerate(fields["removeMemberIds"]) if member == user["id"]]
    details += [{"field": f"removeMemberIds[{index}]", "message": f"{member} isn't in the group."}
                for index, member in enumerate(fields["removeMemberIds"])
                if member != user["id"] and member not in group["memberIds"]]
    if details:
        raise validation_error(details)
    new_ids = [member for member in fields["addMemberIds"]
               if member not in group["memberIds"] and member not in fields["removeMemberIds"]]
    await check_members_follow(user["id"], new_ids, "addMemberIds")
    await store.update_group(group_id, fields["name"], new_ids, fields["removeMemberIds"])
    updated = await store.get_group(group_id, user["id"])
    await notify_added(updated, new_ids, user)
    return success(await store.group_details(updated, user["id"]), "Group updated.")


@router.delete("/{group_id}", summary="Delete a group (leader only)")
async def delete_group(group_id: str, user: dict = Depends(get_current_user)):
    await get_led_group(user, group_id)
    moved = await store.delete_group(group_id)
    return success(None, f"Group deleted. Its {moved} {'list is' if moved == 1 else 'lists are'} now Personal.")
