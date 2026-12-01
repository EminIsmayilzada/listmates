"""lists: notes and to-do lists, with their items embedded."""
from datetime import datetime
from typing import Literal

from beanie import Document, PydanticObjectId
from bson import ObjectId
from pydantic import BaseModel, Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow
from app.models.counter import Counter

# New lists get IDs from list_301 upward, so they never clash with the seed data
# (same number as FIRST_NEW_ID in app/mock_data.py).
FIRST_LIST_NUMBER = 301

Visibility = Literal["personal", "network", "public", "group"]


def new_item_id() -> str:
    return f"item_{ObjectId()}"


class Item(BaseModel):
    """One task inside a list. Not a separate collection."""
    id: str = Field(default_factory=new_item_id)
    text: str
    done: bool = False
    dueDate: str | None = None  # "YYYY-MM-DD"
    repeatDaily: bool = False
    missedOn: list[str] = Field(default_factory=list)  # days ("YYYY-MM-DD") a daily task was not done
    assignees: list[str] = Field(default_factory=list)  # user IDs (group lists)
    calendarEventId: str | None = None  # Google Calendar event made for dueDate
    position: int = 0


class TodoList(Document):
    id: str  # "list_301"; use next_list_id() for new lists
    ownerId: str
    title: str
    description: str = ""
    visibility: Visibility = "personal"
    groupId: PydanticObjectId | None = None  # set when visibility is "group"
    position: int = 0  # order on the owner's dashboard
    items: list[Item] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=utcnow)
    updatedAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "lists"
        indexes = [
            IndexModel([("ownerId", ASCENDING), ("position", ASCENDING)]),
            IndexModel([("ownerId", ASCENDING), ("visibility", ASCENDING)]),
            IndexModel([("groupId", ASCENDING)], sparse=True),
        ]


async def next_list_id() -> str:
    """list_301, list_302, ... from the "lists" counter."""
    return f"list_{FIRST_LIST_NUMBER - 1 + await Counter.next('lists')}"
