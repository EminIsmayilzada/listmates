"""What people do on a list they can see: comments (issue #8).

Every endpoint first checks the list with can_view (app/visibility.py): a list you can't see
answers 404, like a missing one. Someone else's Personal list can't get comments.
"""
from fastapi import APIRouter, Depends, Request

from app import store
from app.auth import get_current_user
from app.envelope import comment_not_found, forbidden, item_not_found, success
from app.notify import notify
from app.permissions import get_social_list, get_viewable_list
from app.validation import check_comment_body, check_list_id, check_object_id, parse_json_object

router = APIRouter(prefix="/api/v1/lists", tags=["comments"])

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
