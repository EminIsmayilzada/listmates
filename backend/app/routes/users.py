"""Profiles and finding people (issue #6).

Anyone signed in can see a profile: name, avatar, bio, links and follower counts. Never another
user's email or Google tokens.
"""
from fastapi import APIRouter, Depends, Query

from app import store
from app.auth import get_current_user
from app.envelope import success, user_not_found
from app.validation import check_search_query, check_user_id

router = APIRouter(prefix="/api/v1/users", tags=["users"])

MAX_SEARCH_RESULTS = 20
PUBLIC_LIST_LIMIT = 4  # same as app/routes/lists.py


@router.get("", summary="Find people by name")
async def search_users(user: dict = Depends(get_current_user),
                       search: str | None = Query(None, description="Part of a name, 1-50 characters.")):
    text = check_search_query(search)
    found = await store.search_users(text, user["id"], MAX_SEARCH_RESULTS)
    noun = "person" if len(found) == 1 else "people"
    return success(found, f"Found {len(found)} {noun}.")


@router.get("/{user_id}", summary="A user's profile")
async def get_profile(user_id: str, user: dict = Depends(get_current_user)):
    check_user_id(user_id)
    profile = await store.get_profile(user_id, user["id"])
    if profile is None:
        raise user_not_found(user_id)
    return success(profile, "Profile found.")


@router.get("/{user_id}/public-lists", summary="A user's Public lists (at most 4)")
async def public_lists(user_id: str, user: dict = Depends(get_current_user)):
    check_user_id(user_id)
    if not await store.user_exists(user_id):
        raise user_not_found(user_id)
    found = await store.public_lists_of(user_id, PUBLIC_LIST_LIMIT)
    noun = "list" if len(found) == 1 else "lists"
    return success(found, f"Found {len(found)} Public {noun}.")
