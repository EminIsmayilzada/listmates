"""The signed-in user's own things under /api/v1/me: their profile settings, Google Calendar, the
follow requests waiting for them, and their tasks across lists (issues #6, #7, #13, #14, #19)."""
from fastapi import APIRouter, Depends, Request

from app import dates, google_api, store
from app.auth import get_current_user
from app.envelope import follow_request_not_found, invalid_token, success
from app.notify import notify
from app.validation import check_profile_body, check_user_id, parse_json_object

router = APIRouter(prefix="/api/v1/me", tags=["me"])

PROFILE_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "additionalProperties": False, "properties": {
        "bio": {"type": "string", "maxLength": 160},
        "socialLinks": {"type": "object", "additionalProperties": False,
                        "description": "Replaces all links. https URLs; \"\" or null removes one.",
                        "properties": {key: {"type": "string", "format": "uri", "nullable": True}
                                       for key in ("instagram", "tiktok", "facebook", "website")}},
        "emailOptOut": {"type": "boolean", "description": "true: no Gmail reminders"}}},
    "example": {"bio": "CS student in Baku. Books and running.",
                "socialLinks": {"instagram": "https://instagram.com/aysel"}, "emailOptOut": False},
}}}}


@router.patch("", summary="Change your bio, links or email setting", openapi_extra=PROFILE_BODY_DOCS)
async def update_me(request: Request, user: dict = Depends(get_current_user)):
    fields = check_profile_body(parse_json_object(await request.body()))
    return success(await store.update_profile(user["id"], fields), "Profile updated.")


@router.post("/calendar/disconnect", summary="Disconnect Google Calendar")
async def disconnect_calendar(user: dict = Depends(get_current_user)):
    """Forgets the stored Google token and asks Google to revoke it. Events already in the calendar
    stay there; new due dates are not synced until the user connects Calendar again."""
    refresh_token = await store.clear_calendar_token(user["id"])
    google_api.forget_access_token(user["id"])
    if refresh_token:
        await google_api.revoke(refresh_token)  # best effort: a failure is only logged
    found = await store.get_user(user["id"])
    if found is None:  # the account was deleted after the cookie was made
        raise invalid_token()
    return success(found, "Google Calendar disconnected.")


@router.get("/follow-requests", summary="People waiting for you to accept them")
async def follow_requests(user: dict = Depends(get_current_user)):
    found = await store.pending_follow_requests(user["id"])
    noun = "request" if len(found) == 1 else "requests"
    return success(found, f"You have {len(found)} follow {noun}.")


@router.post("/follow-requests/{follower_id}/accept", summary="Accept a follow request")
async def accept_follow_request(follower_id: str, user: dict = Depends(get_current_user)):
    check_user_id(follower_id, "followerId")
    if not await store.accept_follow_request(follower_id, user["id"]):
        raise follow_request_not_found(follower_id)
    await notify(follower_id, "follow_accepted", actor_id=user["id"],
                 text=f"{user['name']} accepted your follow request.")
    return success({"userId": follower_id, "status": "accepted"}, "Follow request accepted.")


@router.post("/follow-requests/{follower_id}/decline", summary="Decline a follow request")
async def decline_follow_request(follower_id: str, user: dict = Depends(get_current_user)):
    check_user_id(follower_id, "followerId")
    if not await store.decline_follow_request(follower_id, user["id"]):
        raise follow_request_not_found(follower_id)
    return success({"userId": follower_id, "status": "declined"}, "Follow request declined.")


@router.get("/tasks/today", summary="Your undone tasks due today or repeating daily")
async def tasks_today(user: dict = Depends(get_current_user)):
    found = await store.todays_tasks(user["id"], dates.today_in_baku().isoformat())
    noun = "task" if len(found) == 1 else "tasks"
    return success(found, f"You have {len(found)} {noun} for today.")


@router.get("/tasks", summary="My tasks: your undone tasks and group tasks assigned to you, by due date")
async def my_tasks(user: dict = Depends(get_current_user)):
    found = await store.my_tasks(user["id"])
    noun = "task" if len(found) == 1 else "tasks"
    return success(found, f"You have {len(found)} open {noun}.")
