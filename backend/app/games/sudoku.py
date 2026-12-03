"""The daily Sudoku: one puzzle a day (Baku time), the same for everyone.

data/sudoku.json holds 60 puzzles made by scripts/generate_sudoku.py, each with exactly one
solution. It is loaded once, at import.
"""
import json
import random
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "sudoku.json"
FIRST_DAY = date(2026, 1, 1)  # day 0 of the puzzle order
SHUFFLE_SEED = "listmates-sudoku"
CELLS = 81
BEST_SCORE = 100
POINTS_PER_EXTRA_CHECK = 5
LOWEST_SCORE = 40

PUZZLES: list[dict[str, str]] = json.loads(DATA_FILE.read_text(encoding="utf-8"))

_ORDER = list(range(len(PUZZLES)))
random.Random(SHUFFLE_SEED).shuffle(_ORDER)


def daily_sudoku(day: date) -> dict[str, str]:
    """{"puzzle", "solution"} for `day` (81-digit strings, 0 = empty), the same for every player."""
    return PUZZLES[_ORDER[(day - FIRST_DAY).days % len(_ORDER)]]


def to_grid(text: str) -> list[int]:
    return [int(digit) for digit in text]


def changed_givens(grid: list[int], puzzle: list[int]) -> list[int]:
    """Indexes of the puzzle's given numbers that the grid does not keep."""
    return [index for index, given in enumerate(puzzle) if given and grid[index] != given]


def wrong_cells(grid: list[int], solution: list[int]) -> list[int]:
    """Indexes of filled cells that differ from the solution. Empty cells are not wrong."""
    return [index for index, value in enumerate(grid) if value and value != solution[index]]


def sudoku_score(checks: int) -> int:
    """100 when solved on the first check, 5 less for each extra check, never below 40."""
    return max(LOWEST_SCORE, BEST_SCORE - POINTS_PER_EXTRA_CHECK * (checks - 1))
