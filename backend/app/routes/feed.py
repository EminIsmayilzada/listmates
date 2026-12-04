"""The friends feed (issue #7): recently updated Public and Network lists of the people you follow."""
from fastapi import APIRouter, Depends, Query

from app import nudges, store
from app.auth import get_current_user
from app.envelope import success
from app.validation import check_page_query
from app.visibility import can_view

router = APIRouter(prefix="/api/v1/feed", tags=["feed"])


@router.get("", summary="Recently updated lists of the people you follow")
async def feed(
    user: dict = Depends(get_current_user),
    page: str | None = Query(None, description="Page number, 1 or more. Default 1."),
    per_page: str | None = Query(None, alias="perPage", description="Lists per page, 1-50. Default 10."),
):
    page_number, per_page_number = check_page_query(page, per_page)
    found, total = await store.find_feed(user["id"], page_number, per_page_number)
    # The query already picks only lists the user may see; can_view keeps that true if it changes.
    # Each item also says whether the user can nudge about it (issue #10).
    shown = [await nudges.with_nudge_flags(user, lst) for lst in found if await can_view(user, lst)]
    noun = "list" if total == 1 else "lists"
    return success(shown, f"Found {total} {noun} in your feed.",
                   meta={"total": total, "page": page_number, "perPage": per_page_number})
