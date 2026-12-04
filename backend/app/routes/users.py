"""Profiles, finding people (issue #6) and following them (issue #7).

Anyone signed in can see a profile: name, avatar, bio, links and follower counts. Never another
user's email or Google tokens.
"""
from fastapi import APIRouter, Depends, Query

from app import store
from app.auth import get_current_user
from app.envelope import (cannot_follow_yourself, follow_already_exists, follow_not_found, success,
                          user_not_found)
from app.notify import notify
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


# --- Following (issue #7) ------------------------------------------------------------

async def _existing_user(user_id: str) -> None:
    check_user_id(user_id)
    if not await store.user_exists(user_id):
        raise user_not_found(user_id)


@router.post("/{user_id}/follow", status_code=201, summary="Ask to follow someone")
async def follow(user_id: str, user: dict = Depends(get_current_user)):
    await _existing_user(user_id)
    if user_id == user["id"]:
        raise cannot_follow_yourself()
    if not await store.create_follow_request(user["id"], user_id):
        raise follow_already_exists(await store.get_follow_status(user["id"], user_id) == "following")
    await notify(user_id, "follow_request", actor_id=user["id"], text=f"{user['name']} wants to follow you.")
    return success({"userId": user_id, "followStatus": "pending"}, "Follow request sent.", status_code=201)


@router.delete("/{user_id}/follow", summary="Cancel your follow request, or unfollow")
async def unfollow(user_id: str, user: dict = Depends(get_current_user)):
    check_user_id(user_id)
    status = await store.get_follow_status(user["id"], user_id)
    if not await store.delete_follow(user["id"], user_id):
        raise follow_not_found(user_id)
    message = "Unfollowed." if status == "following" else "Follow request cancelled."
    return success({"userId": user_id, "followStatus": "none"}, message)


@router.get("/{user_id}/followers", summary="The people who follow this user")
async def followers(user_id: str, user: dict = Depends(get_current_user)):
    await _existing_user(user_id)
    found = await store.followers_of(user_id)
    return success(found, f"{len(found)} {'follower' if len(found) == 1 else 'followers'}.")


@router.get("/{user_id}/following", summary="The people this user follows")
async def following(user_id: str, user: dict = Depends(get_current_user)):
    await _existing_user(user_id)
    found = await store.following_of(user_id)
    return success(found, f"Following {len(found)} {'person' if len(found) == 1 else 'people'}.")
