"""follows: followerId asked to follow followingId."""
from datetime import datetime
from typing import Literal

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow


class Follow(Document):
    followerId: str
    followingId: str
    status: Literal["pending", "accepted"] = "pending"
    createdAt: datetime = Field(default_factory=utcnow)
    acceptedAt: datetime | None = None

    class Settings:
        name = "follows"
        indexes = [
            IndexModel([("followerId", ASCENDING), ("followingId", ASCENDING)], unique=True),
            IndexModel([("followingId", ASCENDING), ("status", ASCENDING)]),
        ]
