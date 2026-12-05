"""users: one document per person who signed in with Google."""
from datetime import datetime
from typing import Literal

from beanie import Document
from bson import ObjectId
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow


GOOGLE_SUB_INDEX = "googleSub_unique_when_set"


def new_user_id() -> str:
    return f"user_{ObjectId()}"


class User(Document):
    # String IDs, so the seed users ("user-a") and new users ("user_<hex>") look alike
    # and every other collection can refer to a user with a plain string.
    id: str = Field(default_factory=new_user_id)
    name: str
    email: str
    role: Literal["user", "admin"] = "user"
    googleSub: str | None = None  # Google's stable account ID ("sub" claim)
    avatarUrl: str | None = None
    bio: str = ""
    socialLinks: dict[str, str] = Field(default_factory=dict)  # e.g. {"github": "https://..."}

    # Secret: never return it from the API and never log it. Set only by Connect Google Calendar.
    googleRefreshToken: str | None = None
    googleReconnectNeeded: bool = False  # Google refused the token; ask the user to connect Calendar again
    emailOptOut: bool = False  # no Gmail reminders

    # Streaks (daily tasks and games). Dates are "YYYY-MM-DD" in Asia/Baku.
    currentStreak: int = 0
    longestStreak: int = 0
    lastStreakDate: str | None = None

    createdAt: datetime = Field(default_factory=utcnow)
    updatedAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "users"
        indexes = [
            IndexModel([("email", ASCENDING)], unique=True),
            # Only real Google IDs must be unique. The field is saved as null for users who never
            # signed in with Google (the seed users), and a plain unique or sparse index would count
            # null as a value, so a second such user would fail with E11000. A partial index skips them.
            # The name differs from the old "googleSub_1" index so the two never clash.
            IndexModel([("googleSub", ASCENDING)], name=GOOGLE_SUB_INDEX, unique=True,
                       partialFilterExpression={"googleSub": {"$type": "string"}}),
        ]
