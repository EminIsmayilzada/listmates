"""Who is calling? Reads the login cookie (or a mock token in development) and returns the user.

1. Authorization: Bearer <mock token>: only when APP_ENV is test or development, so Swagger at /docs
   and the Assignment 2 tests keep working. It wins over the cookie, so in Swagger you can act as
   user-b even while your browser is signed in as yourself.
2. The listmates_session cookie set by Google sign-in (app/routes/auth.py): a JWT with the user's
   ID; the user is loaded from MongoDB.

The user comes back as a dict with id, name, email and role.
"""
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.envelope import ApiError, auth_required, invalid_session, invalid_token
from app.mock_data import USERS_BY_TOKEN
from app.models import User
from app.sessions import SESSION_COOKIE, read_session_token

# auto_error=False because we send our own 401 responses.
# Declaring it still adds the "Authorize" button to Swagger at /docs.
bearer_scheme = HTTPBearer(auto_error=False,
                           description="Development only: paste user-a-token, user-b-token or admin-token.")

MOCK_TOKEN_ENVS = ("test", "development")


def mock_tokens_allowed() -> bool:
    return settings.APP_ENV in MOCK_TOKEN_ENVS


async def get_current_user(request: Request,
                           credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict:
    """Use as `user: dict = Depends(get_current_user)` in an endpoint."""
    if request.headers.get("Authorization") is not None and mock_tokens_allowed():
        return _mock_user(credentials)

    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return await _session_user(cookie)

    if request.headers.get("Authorization") is not None:
        raise invalid_token()  # production: mock tokens are switched off
    raise auth_required()


async def current_user_or_none(request: Request) -> dict | None:
    """Like get_current_user, but None instead of a 401: for the Google callback, which a browser
    opens and which must redirect, not answer JSON."""
    try:
        return await get_current_user(request, await bearer_scheme(request))
    except ApiError:
        return None


def _mock_user(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None:  # the header is there, but it is not "Bearer <token>"
        raise invalid_token()
    user = USERS_BY_TOKEN.get(credentials.credentials)
    if user is None:
        raise invalid_token()
    return {key: user[key] for key in ("id", "name", "email", "role")}


async def _session_user(cookie: str) -> dict:
    user_id = read_session_token(cookie)  # None if expired, changed or signed with another secret
    if user_id is None:
        raise invalid_session()
    user = await User.get(user_id)
    if user is None:  # the account was deleted after sign-in
        raise invalid_session()
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}
