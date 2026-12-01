"""groups: a leader and members who share group lists."""
from datetime import datetime

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow


class Group(Document):
    name: str
    leaderId: str  # can assign tasks to members
    memberIds: list[str] = Field(default_factory=list)  # includes the leader
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "groups"
        indexes = [IndexModel([("memberIds", ASCENDING)])]
