"""reports: the AI monthly productivity report, one per user per month."""
from datetime import datetime
from typing import Any

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow


class Report(Document):
    userId: str
    month: str  # "YYYY-MM"
    stats: dict[str, Any] = Field(default_factory=dict)  # computed by code from activity_events
    text: str = ""  # written by the AI from `stats` only
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "reports"
        indexes = [IndexModel([("userId", ASCENDING), ("month", ASCENDING)], unique=True)]
