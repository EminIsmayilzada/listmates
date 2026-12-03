"""puzzles and puzzle_results: the daily word game and Sudoku."""
from datetime import datetime
from typing import Any, Literal

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.models.base import utcnow

PuzzleKind = Literal["word", "sudoku"]


class Puzzle(Document):
    date: str  # "YYYY-MM-DD" in Asia/Baku; one puzzle of each kind per day
    kind: PuzzleKind
    data: dict[str, Any] = Field(default_factory=dict)  # what the player sees
    solution: dict[str, Any] = Field(default_factory=dict)  # never sent to the client
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "puzzles"
        indexes = [IndexModel([("date", ASCENDING), ("kind", ASCENDING)], unique=True)]


class PuzzleResult(Document):
    puzzleId: PydanticObjectId
    userId: str
    kind: PuzzleKind
    date: str
    guesses: list[str] = Field(default_factory=list)  # the word game: the words tried so far, in order
    checks: int = 0  # Sudoku: how many times "Check" was pressed
    finished: bool = False  # solved, or out of guesses; nothing changes after this
    solved: bool = False
    score: int = 0
    durationSeconds: int | None = None  # from startedAt to finishedAt
    startedAt: datetime | None = None  # the first move
    finishedAt: datetime | None = None
    createdAt: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "puzzle_results"
        indexes = [
            IndexModel([("puzzleId", ASCENDING), ("userId", ASCENDING)], unique=True),
            IndexModel([("puzzleId", ASCENDING), ("score", DESCENDING)]),
        ]
