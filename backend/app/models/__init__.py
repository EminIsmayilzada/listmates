"""Beanie documents, one per MongoDB collection. Register new ones in ALL_MODELS."""
from app.models.activity import ActivityEvent
from app.models.counter import Counter
from app.models.follow import Follow
from app.models.group import Group
from app.models.lists import Item, TodoList, next_item_ids, next_list_id
from app.models.notification import Notification
from app.models.puzzle import Puzzle, PuzzleResult
from app.models.report import Report
from app.models.social import Comment, Nudge, Reaction
from app.models.user import User

ALL_MODELS = [
    User, Follow, TodoList, Comment, Reaction, Nudge, Notification,
    Group, Puzzle, PuzzleResult, Report, ActivityEvent, Counter,
]

__all__ = [
    "ALL_MODELS", "ActivityEvent", "Comment", "Counter", "Follow", "Group", "Item",
    "Notification", "Nudge", "Puzzle", "PuzzleResult", "Reaction", "Report",
    "TodoList", "User", "next_item_ids", "next_list_id",
]
