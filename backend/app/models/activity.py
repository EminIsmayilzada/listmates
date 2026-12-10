"""activity_events: the only input for the AI monthly report (see CLAUDE.md)."""
from datetime import datetime
from typing import Any, Literal

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow

ActivityType = Literal["task_created", "task_completed", "task_missed", "nudge_received", "game_played"]


class ActivityEvent(Document):
    userId: str
    type: ActivityType
    listId: str | None = None
    itemId: str | None = None
    actorId: str | None = None  # e.g. who sent the nudge
    data: dict[str, Any] = Field(default_factory=dict)  # e.g. {"kind": "sudoku", "score": 80}
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "activity_events"
        indexes = [
            IndexModel([("userId", ASCENDING), ("createdAt", ASCENDING)]),
            # The tasks_completed monitoring rule counts one type for all users, every minute.
            IndexModel([("type", ASCENDING), ("createdAt", ASCENDING)]),
        ]
