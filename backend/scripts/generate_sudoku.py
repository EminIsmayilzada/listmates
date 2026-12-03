"""Make the daily Sudoku puzzles: python scripts/generate_sudoku.py (run from backend/).

Writes app/games/data/sudoku.json: 60 puzzles, each with exactly one solution and 30-36 givens,
as [{"puzzle": "81 digits, 0 = empty", "solution": "81 digits"}]. The random seed is fixed, so
running it again gives the same file. The JSON is committed; the app never runs this script.
"""
import json
import random
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # so "app" can be imported when run as a script

from app.games.sudoku_solver import box_of, count_solutions, is_valid_solution  # noqa: E402

OUTPUT = BACKEND / "app" / "games" / "data" / "sudoku.json"
COUNT = 60
MIN_GIVENS, MAX_GIVENS = 30, 36
SEED = "listmates-sudoku-generator"


def full_grid(rng: random.Random) -> list[int]:
    """A random, completely filled valid grid (backtracking, digits tried in random order)."""
    grid = [0] * 81

    def allowed(index: int, value: int) -> bool:
        row, col, box = index // 9, index % 9, box_of(index)
        return not any(grid[other] == value for other in range(81)
                       if other // 9 == row or other % 9 == col or box_of(other) == box)

    def fill(index: int) -> bool:
        if index == 81:
            return True
        digits = list(range(1, 10))
        rng.shuffle(digits)
        for value in digits:
            if allowed(index, value):
                grid[index] = value
                if fill(index + 1):
                    return True
        grid[index] = 0
        return False

    fill(0)
    return grid


def make_puzzle(rng: random.Random) -> tuple[list[int], list[int]]:
    """Empty cells of a full grid in random order, keeping only removals that leave exactly one
    solution, until the chosen number of givens is reached. Start again if it gets stuck."""
    while True:
        solution = full_grid(rng)
        target = rng.randint(MIN_GIVENS, MAX_GIVENS)
        puzzle = list(solution)
        givens = 81
        cells = list(range(81))
        rng.shuffle(cells)
        for index in cells:
            if givens == target:
                break
            kept = puzzle[index]
            puzzle[index] = 0
            if count_solutions(puzzle) == 1:
                givens -= 1
            else:
                puzzle[index] = kept
        if givens == target:
            return puzzle, solution


def check(puzzle: list[int], solution: list[int]) -> None:
    givens = sum(1 for value in puzzle if value)
    assert MIN_GIVENS <= givens <= MAX_GIVENS, givens
    assert is_valid_solution(solution)
    assert all(value in (0, solution[index]) for index, value in enumerate(puzzle))
    assert count_solutions(puzzle) == 1


def main() -> None:
    rng = random.Random(SEED)
    entries, seen = [], set()
    while len(entries) < COUNT:
        puzzle, solution = make_puzzle(rng)
        text = "".join(map(str, puzzle))
        if text in seen:
            continue
        check(puzzle, solution)
        seen.add(text)
        entries.append({"puzzle": text, "solution": "".join(map(str, solution))})
        print(f"{len(entries)}/{COUNT}: {sum(1 for value in puzzle if value)} givens")
    OUTPUT.write_text("[\n" + ",\n".join(json.dumps(entry) for entry in entries) + "\n]\n", encoding="utf-8")
    print(f"Wrote {COUNT} puzzles to {OUTPUT.relative_to(BACKEND)}")


if __name__ == "__main__":
    main()
