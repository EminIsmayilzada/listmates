"""The login cookie: a JWT with the user's ID, signed with JWT_SECRET, valid for 7 days."""
from datetime import timedelta

import jwt

from app.config import settings
from app.models.base import utcnow

SESSION_COOKIE = "listmates_session"
SESSION_DAYS = 7
SESSION_MAX_AGE = SESSION_DAYS * 24 * 60 * 60  # seconds, for the cookie's Max-Age
ALGORITHM = "HS256"


def create_session_token(user_id: str) -> str:
    now = utcnow()
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(days=SESSION_DAYS)}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)


def read_session_token(token: str) -> str | None:
    """The user ID in a valid token, or None if it is expired, changed or signed with another secret."""
    if not settings.JWT_SECRET:
        return None
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM],
                             options={"require": ["sub", "exp"]})
    except jwt.InvalidTokenError:
        return None
    user_id = payload.get("sub")
    return user_id if isinstance(user_id, str) and user_id else None
