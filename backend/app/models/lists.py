"""lists: notes and to-do lists, with their items embedded."""
from datetime import datetime
from typing import Literal

from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from pymongo import ASCENDING, IndexModel

from app.models.base import utcnow
from app.models.counter import Counter

# New lists get IDs from list_301 upward, so they never clash with the seed data
# (same number as FIRST_NEW_ID in app/mock_data.py).
FIRST_LIST_NUMBER = 301
# New items get IDs from item_1001 upward; the seed items use item_1 to item_23
# (same number as FIRST_NEW_ITEM_ID in app/mock_data.py).
FIRST_ITEM_NUMBER = 1001

Visibility = Literal["personal", "network", "public", "group"]


class Item(BaseModel):
    """One task inside a list. Not a separate collection."""
    id: str  # "item_1001"; use next_item_ids() for new items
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
    # The list's notes: a BlockNote editor document (a JSON array of blocks). Never sent to the AI.
    notes: list[dict] = Field(default_factory=list)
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


async def next_item_ids(count: int) -> list[str]:
    """`count` new item IDs (item_1001, item_1002, ...) from the "items" counter."""
    if count == 0:
        return []
    last = FIRST_ITEM_NUMBER - 1 + await Counter.next("items", count)
    return [f"item_{number}" for number in range(last - count + 1, last + 1)]
