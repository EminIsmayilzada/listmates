"""comments, reactions and nudges: what followers do on someone's list."""
from datetime import datetime

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.models.base import utcnow


class Comment(Document):
    listId: str
    itemId: str | None = None  # None: a comment on the whole list
    authorId: str
    text: str
    createdAt: datetime = Field(default_factory=utcnow)
    updatedAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "comments"
        indexes = [IndexModel([("listId", ASCENDING), ("createdAt", ASCENDING)])]


class Reaction(Document):
    listId: str
    itemId: str | None = None
    userId: str
    emoji: str
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "reactions"
        indexes = [
            # The same person can use the same emoji only once on the same target.
            # itemId null means "the whole list", so null must count here: no partial index.
            IndexModel([("listId", ASCENDING), ("itemId", ASCENDING),
                        ("userId", ASCENDING), ("emoji", ASCENDING)], unique=True),
        ]


class Nudge(Document):
    fromId: str
    toId: str
    listId: str
    itemId: str | None = None
    day: str | None = None  # "YYYY-MM-DD" in Baku: one nudge per task per sender per day
    emoji: str | None = None  # one of validation.NUDGE_EMOJIS, or None for a plain nudge
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "nudges"
        indexes = [
            IndexModel([("toId", ASCENDING), ("createdAt", DESCENDING)]),
            # Two nudges sent at once can't both be saved. Partial: older nudges have no day.
            IndexModel([("fromId", ASCENDING), ("listId", ASCENDING), ("itemId", ASCENDING), ("day", ASCENDING)],
                       name="one_nudge_per_task_per_day", unique=True,
                       partialFilterExpression={"day": {"$type": "string"}}),
        ]
