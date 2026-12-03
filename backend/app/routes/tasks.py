"""The signed-in user's own tasks across lists (issue #19)."""
from fastapi import APIRouter, Depends

from app import dates, store
from app.auth import get_current_user
from app.envelope import success

router = APIRouter(prefix="/api/v1/me", tags=["tasks"])


@router.get("/tasks/today", summary="Your undone tasks due today or repeating daily")
async def tasks_today(user: dict = Depends(get_current_user)):
    found = await store.todays_tasks(user["id"], dates.today_in_baku().isoformat())
    noun = "task" if len(found) == 1 else "tasks"
    return success(found, f"You have {len(found)} {noun} for today.")
