"""notifications: the bell menu. Create them with app.notify.notify()."""
from datetime import datetime

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.models.base import utcnow


class Notification(Document):
    userId: str  # who receives it
    type: str  # e.g. "follow_request", "comment", "nudge"
    actorId: str | None = None  # who caused it (None for system messages)
    listId: str | None = None
    itemId: str | None = None
    text: str = ""
    read: bool = False
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "notifications"
        indexes = [IndexModel([("userId", ASCENDING), ("read", ASCENDING), ("createdAt", DESCENDING)])]
