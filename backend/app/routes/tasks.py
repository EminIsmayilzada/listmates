"""The signed-in user's own things under /api/v1/me: their profile settings and their tasks
across lists (issues #6, #19)."""
from fastapi import APIRouter, Depends, Request

from app import dates, store
from app.auth import get_current_user
from app.envelope import success
from app.validation import check_profile_body, parse_json_object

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


@router.get("/tasks/today", summary="Your undone tasks due today or repeating daily")
async def tasks_today(user: dict = Depends(get_current_user)):
    found = await store.todays_tasks(user["id"], dates.today_in_baku().isoformat())
    noun = "task" if len(found) == 1 else "tasks"
    return success(found, f"You have {len(found)} {noun} for today.")
