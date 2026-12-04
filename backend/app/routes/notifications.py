"""The notifications bell (issue #11): your notifications, newest first, the unread count, and
marking them read. Only your own: another user's notification gets the same 404 as a missing one.

Notifications are created by the features themselves through app.notify.notify().
"""
from fastapi import APIRouter, Depends, Query

from app import store
from app.auth import get_current_user
from app.envelope import notification_not_found, success
from app.validation import check_notification_id, check_page_query

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])

DEFAULT_PER_PAGE = 20


@router.get("", summary="Your notifications, newest first")
async def list_notifications(
    user: dict = Depends(get_current_user),
    page: str | None = Query(None, description="Page number, 1 or more. Default 1."),
    per_page: str | None = Query(None, alias="perPage",
                                 description=f"Notifications per page, 1-50. Default {DEFAULT_PER_PAGE}."),
):
    page_number, per_page_number = check_page_query(page, per_page, default_per_page=DEFAULT_PER_PAGE)
    found, total = await store.find_notifications(user["id"], page_number, per_page_number)
    unread = await store.count_unread_notifications(user["id"])
    noun = "notification" if total == 1 else "notifications"
    return success(found, f"Found {total} {noun}.",
                   meta={"total": total, "page": page_number, "perPage": per_page_number, "unread": unread})


@router.get("/unread-count", summary="How many of your notifications are unread")
async def unread_count(user: dict = Depends(get_current_user)):
    count = await store.count_unread_notifications(user["id"])
    return success({"unread": count}, f"You have {count} unread.")


@router.post("/read-all", summary="Mark all your notifications read")
async def read_all(user: dict = Depends(get_current_user)):
    updated = await store.mark_all_notifications_read(user["id"])
    return success({"updated": updated}, "All notifications marked as read.")


@router.post("/{notification_id}/read", summary="Mark one of your notifications read")
async def read_one(notification_id: str, user: dict = Depends(get_current_user)):
    check_notification_id(notification_id)
    found = await store.mark_notification_read(user["id"], notification_id)
    if found is None:
        raise notification_not_found(notification_id)
    return success(found, "Notification marked as read.")
