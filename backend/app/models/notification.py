"""notifications: the bell menu. Create them with app.notify.notify()."""
from datetime import datetime

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.models.base import utcnow


# The types the app creates. The bell (GET /notifications) links each one somewhere:
# see link_for() in app/store.py.
NOTIFICATION_TYPES = ("follow_request", "follow_accepted", "comment", "reaction", "nudge",
                      "assignment", "game_reminder", "group_added", "meeting")


class Notification(Document):
    userId: str  # who receives it
    type: str  # one of NOTIFICATION_TYPES
    actorId: str | None = None  # who caused it (None for system messages)
    listId: str | None = None
    itemId: str | None = None
    groupId: str | None = None  # group_added, meeting
    url: str | None = None  # meeting: the Google Meet link (https only)
    text: str = ""
    read: bool = False
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "notifications"
        indexes = [IndexModel([("userId", ASCENDING), ("read", ASCENDING), ("createdAt", DESCENDING)])]
