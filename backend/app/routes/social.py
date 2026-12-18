"""What people do on a list they can see: comments (issue #8), emoji reactions (issue #9) and
nudges about missed daily tasks (issue #10).

Every endpoint first checks the list with can_view (app/visibility.py): a list you can't see
answers 404, like a missing one. Someone else's Personal list can't get comments or reactions.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request

from app import dates, emails, nudges, store
from app.auth import get_current_user
from app.envelope import (comment_not_found, forbidden, item_not_found, nudge_already_sent, success,
                          task_not_missed)
from app.notify import notify
from app.permissions import get_social_list, get_viewable_list
from app.validation import (LIST_REACTION_EMOJIS, NUDGE_EMOJIS, TASK_REACTION_EMOJIS, check_comment_body,
                            check_emoji, check_item_id, check_item_query, check_list_id, check_nudge_body,
                            check_object_id, parse_json_object)

router = APIRouter(prefix="/api/v1/lists", tags=["comments, reactions and nudges"])

COMMENT_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "required": ["text"], "additionalProperties": False, "properties": {
        "text": {"type": "string", "minLength": 1, "maxLength": 500},
        "itemId": {"type": "string", "pattern": "^item_[0-9]+$", "nullable": True,
                   "description": "Optional: the task the comment is about."}}},
    "example": {"text": "Great list! Spirited Away is my favourite."},
}}}}


def _require_item(lst: dict, item_id: str | None) -> dict | None:
    """The item of the list, or None when item_id is None. 404 if the list has no such item."""
    if item_id is None:
        return None
    for item in lst["items"]:
        if item["id"] == item_id:
            return item
    raise item_not_found(item_id)


# --- Comments (issue #8) ------------------------------------------------------------

@router.get("/{list_id}/comments", summary="Comments on a list, oldest first")
async def list_comments(list_id: str, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    await get_viewable_list(user, list_id)
    found = await store.find_comments(list_id)
    return success(found, f"Found {len(found)} {'comment' if len(found) == 1 else 'comments'}.")


@router.post("/{list_id}/comments", status_code=201, summary="Comment on a list",
             openapi_extra=COMMENT_BODY_DOCS)
async def add_comment(list_id: str, request: Request, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    lst = await get_social_list(user, list_id)
    fields = check_comment_body(parse_json_object(await request.body()))
    _require_item(lst, fields["itemId"])
    comment = await store.add_comment(list_id, user["id"], fields["text"], fields["itemId"])
    await notify(lst["ownerId"], "comment", actor_id=user["id"], list_id=list_id, item_id=fields["itemId"],
                 text=f"{user['name']} commented on '{lst['title']}'.")
    return success(comment, "Comment added.", status_code=201)


@router.delete("/{list_id}/comments/{comment_id}", summary="Delete a comment (its author or the list's owner)")
async def delete_comment(list_id: str, comment_id: str, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    check_object_id(comment_id, "commentId", "Comment")
    lst = await get_viewable_list(user, list_id)
    comment = await store.get_comment(list_id, comment_id)
    if comment is None:
        raise comment_not_found(comment_id)
    if user["id"] not in (comment["authorId"], lst["ownerId"]):
        raise forbidden("Only the comment's author or the list's owner can delete it.")
    await store.delete_comment(comment_id)
    return success(None, "Comment deleted.")


# --- Reactions (issue #9) -----------------------------------------------------------

ITEM_QUERY = Query(None, alias="itemId", description="React to this task instead of the whole list.")


async def _reaction_target(user: dict, list_id: str, emoji: str,
                           item_id: str | None) -> tuple[dict, str, dict | None]:
    """Check the IDs, the emoji and that the user may react here. Returns (list, emoji, item)."""
    check_list_id(list_id)
    check_item_query(item_id)
    emoji = check_emoji(emoji, on_task=item_id is not None)
    lst = await get_social_list(user, list_id)
    return lst, emoji, _require_item(lst, item_id)


async def _target_summary(list_id: str, user_id: str, item_id: str | None, emoji: str) -> dict:
    counts = await store.reaction_counts(list_id, user_id, LIST_REACTION_EMOJIS, TASK_REACTION_EMOJIS)
    target = counts["list"] if item_id is None else counts["items"].get(item_id, [])
    found = next((entry for entry in target if entry["emoji"] == emoji), None)
    return {"emoji": emoji, "itemId": item_id, "count": found["count"] if found else 0,
            "reacted": bool(found and found["reacted"])}


@router.get("/{list_id}/reactions", summary="Reaction counts on a list and its tasks")
async def list_reactions(list_id: str, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    lst = await get_viewable_list(user, list_id)
    counts = await store.reaction_counts(list_id, user["id"], LIST_REACTION_EMOJIS, TASK_REACTION_EMOJIS)
    item_ids = {item["id"] for item in lst["items"]}  # tasks deleted since are left out
    counts["items"] = {item_id: found for item_id, found in counts["items"].items() if item_id in item_ids}
    return success(counts, "Reactions found.")


@router.put("/{list_id}/reactions/{emoji}", summary="Add your reaction (to the list, or a task with ?itemId=)")
async def add_reaction(list_id: str, emoji: str, user: dict = Depends(get_current_user),
                       item_id: str | None = ITEM_QUERY):
    lst, emoji, item = await _reaction_target(user, list_id, emoji, item_id)
    added = await store.add_reaction(list_id, item_id, user["id"], emoji)
    if added:
        target = f"'{lst['title']}'" if item is None else f"'{item['text']}' in '{lst['title']}'"
        await notify(lst["ownerId"], "reaction", actor_id=user["id"], list_id=list_id, item_id=item_id,
                     text=f"{user['name']} reacted {emoji} to {target}.")
    message = "Reaction added." if added else "You had already added this reaction."
    return success(await _target_summary(list_id, user["id"], item_id, emoji), message)


@router.delete("/{list_id}/reactions/{emoji}", summary="Remove your reaction")
async def remove_reaction(list_id: str, emoji: str, user: dict = Depends(get_current_user),
                          item_id: str | None = ITEM_QUERY):
    _, emoji, _ = await _reaction_target(user, list_id, emoji, item_id)
    removed = await store.remove_reaction(list_id, item_id, user["id"], emoji)
    message = "Reaction removed." if removed else "You had not added this reaction."
    return success(await _target_summary(list_id, user["id"], item_id, emoji), message)


# --- Nudges (issue #10) ---------------------------------------------------------------

NUDGE_BODY_DOCS = {"requestBody": {"required": False, "content": {"application/json": {
    "schema": {"type": "object", "additionalProperties": False, "properties": {
        "emoji": {"type": "string", "enum": list(NUDGE_EMOJIS), "nullable": True,
                  "description": "Optional: shown in the notification and the email."}}},
    "example": {"emoji": "🐌"},
}}}}


@router.post("/{list_id}/items/{item_id}/nudge", status_code=201,
             summary="Nudge a friend about a daily task they missed", openapi_extra=NUDGE_BODY_DOCS)
async def nudge(list_id: str, item_id: str, request: Request, background: BackgroundTasks,
                user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    check_item_id(item_id)
    lst = await get_viewable_list(user, list_id)
    item = _require_item(lst, item_id)
    if lst["ownerId"] == user["id"] or not await store.is_accepted_follower(user["id"], lst["ownerId"]):
        raise forbidden("Only people who follow the list's owner can nudge them.")
    emoji = check_nudge_body(await request.body())
    if not nudges.recently_missed(item):
        raise task_not_missed()
    if not await store.save_nudge(user["id"], lst["ownerId"], list_id, item_id, dates.today_in_baku().isoformat(),
                                  emoji):
        raise nudge_already_sent()
    first_name = user["name"].split()[0]
    await notify(lst["ownerId"], "nudge", actor_id=user["id"], list_id=list_id, item_id=item_id,
                 text=f"{first_name} nudged you {emoji + ' ' if emoji else ''}about '{item['text']}'")
    await store.log_activity(lst["ownerId"], "nudge_received", list_id, item_id, actorId=user["id"])
    # After the response, so Gmail can never slow down or break the nudge (skipped if they opted out).
    background.add_task(emails.send_nudge_email, lst["ownerId"], user["name"], item["text"], list_id, emoji)
    return success({"listId": list_id, "itemId": item_id, "toId": lst["ownerId"], "emoji": emoji, "canNudge": False},
                   "Nudge sent.", status_code=201)
