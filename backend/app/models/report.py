"""reports: the AI monthly productivity report, one per user per month."""
from datetime import datetime
from typing import Any

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow


class Report(Document):
    userId: str
    month: str  # "YYYY-MM" (Asia/Baku)
    stats: dict[str, Any] = Field(default_factory=dict)  # computed by code from activity_events
    # Written by the AI from `stats` only: headline, observations, comparison, tips.
    # None when the AI failed; the report still has its stats.
    ai: dict[str, Any] | None = None
    text: str = ""  # plain-text version of `ai` ("" when ai is None)
    createdAt: datetime = Field(default_factory=utcnow)
    updatedAt: datetime = Field(default_factory=utcnow)  # changes each time the report is generated again

    class Settings:
        name = "reports"
        indexes = [IndexModel([("userId", ASCENDING), ("month", ASCENDING)], unique=True)]
