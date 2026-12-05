"""CRUD endpoints for the main resource, lists (docs/API.md, section 7)."""
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request

from app import calendar_sync, nudges, store
from app.auth import get_current_user
from app.envelope import forbidden, public_limit_reached, success, validation_error
from app.notify import notify
from app.permissions import (get_editable_list, get_list_for_editing, get_viewable_list, is_group_editor,
                             owner_filter_for)
from app.visibility import is_admin
from app.validation import (check_list_body, check_list_id, check_list_query, check_notes_body, check_order_body,
                            parse_json_object)

router = APIRouter(prefix="/api/v1/lists", tags=["lists"])

PUBLIC_LIST_LIMIT = 4

# We read the body ourselves (after the token and ownership checks), so this
# only tells Swagger at /docs what a body looks like.
LIST_BODY_DOCS = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {
            "schema": {"type": "object", "properties": {
                "title": {"type": "string", "minLength": 3, "maxLength": 60},
                "description": {"type": "string", "maxLength": 300},
                "visibility": {"type": "string", "enum": ["personal", "network", "public", "group"]},
                "groupId": {"type": "string", "pattern": "^[0-9a-f]{24}$", "nullable": True,
                            "description": "Required when visibility is group: a group the owner belongs to."},
                "items": {"type": "array", "maxItems": 50, "items": {"type": "object", "properties": {
                    "id": {"type": "string", "pattern": "^item_[0-9]+$",
                           "description": "Send it back to keep the item's ID; leave it out for a new item."},
                    "text": {"type": "string", "minLength": 1, "maxLength": 120},
                    "done": {"type": "boolean"},
                    "dueDate": {"type": "string", "format": "date", "nullable": True},
                    "repeatDaily": {"type": "boolean"},
                    "assignees": {"type": "array", "items": {"type": "string"},
                                  "description": "Group lists only: IDs of group members. Leave it out "
                                                 "to keep the task's current assignees."}}}},
                "notes": {"type": "array", "items": {"type": "object"},
                          "description": "BlockNote editor blocks (max 100 KB). Leave it out of a PUT "
                                         "to keep the current notes."}}},
            "example": {"title": "Gifts for December", "description": "Ideas for the New Year.",
                        "visibility": "personal",
                        "items": [{"text": "Book for Leyla", "dueDate": "2026-12-20"}]},
        }},
    }
}


def order_body_docs(field: str, example: list[str]) -> dict:
    """Swagger description of the body of the two order endpoints."""
    return {"requestBody": {"required": True, "content": {"application/json": {
        "schema": {"type": "object", "required": [field], "additionalProperties": False, "properties": {
            field: {"type": "array", "uniqueItems": True, "items": {"type": "string"}}}},
        "example": {field: example}}}}}


async def check_group(owner_id: str, fields: dict) -> None:
    """A group list must be in a group its owner leads or belongs to.

    A group that does not exist gets the same answer as one the owner is not in.
    """
    if fields["visibility"] == "group" and not await store.is_group_member(owner_id, fields["groupId"]):
        raise validation_error([{"field": "groupId",
                                 "message": "groupId must be a group the list's owner belongs to."}])


async def check_assignees(fields: dict) -> None:
    """Tasks of a group list can only be assigned to members of its group (issue #13)."""
    if fields["visibility"] != "group":
        return
    group = await store.get_group(fields["groupId"], "")
    members = set(group["memberIds"]) if group else set()
    details = [{"field": f"items[{index}].assignees", "message": f"{assignee} isn't a member of this group."}
               for index, item in enumerate(fields["items"])
               for assignee in item["assignees"] or [] if assignee not in members]
    if details:
        raise validation_error(details)


async def notify_new_assignees(user: dict, before: dict | None, after: dict) -> None:
    """Tell each person newly assigned to a task (not the one who assigned themselves)."""
    old = {item["id"]: set(item.get("assignees", [])) for item in (before or {"items": []})["items"]}
    for item in after["items"]:
        for assignee in item.get("assignees", []):
            if assignee not in old.get(item["id"], set()):
                await notify(assignee, "assignment", actor_id=user["id"], list_id=after["id"], item_id=item["id"],
                             text=f"{user['name']} assigned you '{item['text']}' in '{after['title']}'.")


@router.get("", summary="List your lists (all lists for admin)")
async def list_lists(
    user: dict = Depends(get_current_user),
    page: str | None = Query(None, description="Page number, 1 or more. Default 1."),
    per_page: str | None = Query(None, alias="perPage", description="Lists per page, 1-50. Default 10."),
    visibility: str | None = Query(None, description="personal, network, public or group"),
    owner_id: str | None = Query(None, alias="ownerId", description="Admin only: show this user's lists"),
):
    page_number, per_page_number, visibility = check_list_query(page, per_page, visibility)
    owner = owner_filter_for(user, owner_id)
    found = await store.find_lists(owner_id=owner, visibility=visibility)
    start = (page_number - 1) * per_page_number
    noun = "list" if len(found) == 1 else "lists"
    return success(found[start:start + per_page_number], f"Found {len(found)} {noun}.",
                   meta={"total": len(found), "page": page_number, "perPage": per_page_number})


@router.get("/{list_id}", summary="Get a list you can see")
async def get_one_list(list_id: str, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    found = await get_viewable_list(user, list_id)
    return success(await nudges.with_nudge_flags(user, found), "List found.")


@router.post("", status_code=201, summary="Create a list", openapi_extra=LIST_BODY_DOCS)
async def create_list(request: Request, background: BackgroundTasks, user: dict = Depends(get_current_user)):
    fields = check_list_body(parse_json_object(await request.body()), replacing=False)
    await check_group(user["id"], fields)
    await check_assignees(fields)
    if fields["visibility"] == "public" and await store.count_public(user["id"]) >= PUBLIC_LIST_LIMIT:
        raise public_limit_reached()
    new_list = await store.create_list(user["id"], fields)
    await notify_new_assignees(user, None, new_list)
    background.add_task(calendar_sync.sync_list_events, new_list["id"], [], new_list["items"], user["id"])
    return success(new_list, "List created successfully.", status_code=201,
                   headers={"Location": f"/api/v1/lists/{new_list['id']}"})


# Must stay above PUT /{list_id}, or "order" would be taken as a list ID.
@router.put("/order", summary="Reorder your lists",
            openapi_extra=order_body_docs("listIds", ["list_103", "list_101", "list_102"]))
async def reorder_lists(request: Request, user: dict = Depends(get_current_user)):
    body = parse_json_object(await request.body())
    list_ids = check_order_body(body, "listIds", await store.list_ids_of(user["id"]))
    return success(await store.reorder_lists(user["id"], list_ids), "List order saved.")


@router.put("/{list_id}/items/order", summary="Reorder a list's items (owner, or group members)",
            openapi_extra=order_body_docs("itemIds", ["item_7", "item_6"]))
async def reorder_items(list_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    existing = await get_list_for_editing(user, list_id, allow_admin=False)
    body = parse_json_object(await request.body())
    item_ids = check_order_body(body, "itemIds", [item["id"] for item in existing["items"]])
    return success(await store.reorder_items(list_id, item_ids), "Item order saved.")


NOTES_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "required": ["notes"], "additionalProperties": False, "properties": {
        "notes": {"type": "array", "items": {"type": "object"}, "description": "BlockNote blocks, max 100 KB"}}},
    "example": {"notes": [{"type": "paragraph", "content": [{"type": "text", "text": "Bring snacks", "styles": {}}]}]},
}}}}


@router.put("/{list_id}/notes", summary="Save a list's notes (owner, admin or group members)",
            openapi_extra=NOTES_BODY_DOCS)
async def save_notes(list_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    await get_list_for_editing(user, list_id)
    notes = check_notes_body(parse_json_object(await request.body()))
    return success(await store.save_notes(list_id, notes), "Notes saved.")


@router.put("/{list_id}", summary="Replace a list (owner, admin or group members)", openapi_extra=LIST_BODY_DOCS)
async def replace_list(list_id: str, request: Request, background: BackgroundTasks,
                       user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    existing = await get_list_for_editing(user, list_id)
    fields = check_list_body(parse_json_object(await request.body()), replacing=True)
    if (existing["ownerId"] != user["id"] and not is_admin(user) and await is_group_editor(user, existing)
            and (fields["visibility"], fields["groupId"]) != ("group", existing["groupId"])):
        raise forbidden("Only the owner of a group list can change who sees it.")
    await check_group(existing["ownerId"], fields)
    await check_assignees(fields)
    # A list that is already Public does not count against its own limit.
    if (fields["visibility"] == "public"
            and await store.count_public(existing["ownerId"], exclude_id=list_id) >= PUBLIC_LIST_LIMIT):
        raise public_limit_reached()
    # The monthly report credits whoever did the work: the owner or a member of the list's group.
    # An admin who is neither changes it on the owner's behalf, so the owner keeps the credit.
    by_editor = existing["ownerId"] == user["id"] or await is_group_editor(user, existing)
    credit_user_id = user["id"] if by_editor else existing["ownerId"]
    before = await store.list_for_calendar(list_id)  # with the calendar event IDs the API hides
    updated = await store.replace_list(list_id, fields, credit_user_id=credit_user_id)
    await notify_new_assignees(user, existing, updated)
    # Only the owner's calendar, whoever edited the list (issue #14).
    background.add_task(calendar_sync.sync_list_events, list_id, before["items"], updated["items"],
                        existing["ownerId"])
    return success(updated, "List updated successfully.")


@router.delete("/{list_id}", summary="Delete a list (owner or admin)")
async def delete_list(list_id: str, background: BackgroundTasks, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    existing = await get_editable_list(user, list_id)
    before = await store.list_for_calendar(list_id)
    await store.delete_list(list_id)
    background.add_task(calendar_sync.sync_list_events, list_id, before["items"], [], existing["ownerId"])
    return success(None, f"List {list_id} was deleted.")
