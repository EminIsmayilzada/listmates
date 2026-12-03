"""A small Sudoku solver, used to make sure every puzzle has exactly one solution.

Grids are lists of 81 ints, row by row, 0 for an empty cell. Used by scripts/generate_sudoku.py
and the tests; the game itself only compares with the stored solution.
"""
ALL_DIGITS = 0b1111111110  # bits 1-9


def box_of(index: int) -> int:
    row, col = divmod(index, 9)
    return (row // 3) * 3 + col // 3


def count_solutions(grid: list[int], limit: int = 2) -> int:
    """How many solutions the grid has, counting no further than `limit` (2 is enough to tell
    "exactly one" from "more than one"). A grid that already breaks a rule has 0."""
    cells = list(grid)
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    for index, value in enumerate(cells):
        if value:
            bit = 1 << value
            row, col, box = index // 9, index % 9, box_of(index)
            if rows[row] & bit or cols[col] & bit or boxes[box] & bit:
                return 0
            rows[row] |= bit
            cols[col] |= bit
            boxes[box] |= bit
    empties = [index for index, value in enumerate(cells) if value == 0]
    found = 0

    def search() -> None:
        nonlocal found
        # Fill the empty cell with the fewest possible digits first: much faster than in order.
        best, best_mask, best_count = None, 0, 10
        for index in empties:
            if cells[index]:
                continue
            mask = ALL_DIGITS & ~(rows[index // 9] | cols[index % 9] | boxes[box_of(index)])
            count = mask.bit_count()
            if count == 0:
                return  # dead end
            if count < best_count:
                best, best_mask, best_count = index, mask, count
        if best is None:
            found += 1  # every cell is filled
            return
        row, col, box = best // 9, best % 9, box_of(best)
        for value in range(1, 10):
            bit = 1 << value
            if not best_mask & bit:
                continue
            cells[best] = value
            rows[row] |= bit
            cols[col] |= bit
            boxes[box] |= bit
            search()
            cells[best] = 0
            rows[row] &= ~bit
            cols[col] &= ~bit
            boxes[box] &= ~bit
            if found >= limit:
                return

    search()
    return found


def is_valid_solution(grid: list[int]) -> bool:
    """Every row, column and 3x3 box holds 1-9 exactly once."""
    if len(grid) != 81 or any(value not in range(1, 10) for value in grid):
        return False
    groups: dict[tuple[str, int], set[int]] = {}
    for index, value in enumerate(grid):
        for key in (("row", index // 9), ("col", index % 9), ("box", box_of(index))):
            groups.setdefault(key, set()).add(value)
    return all(len(values) == 9 for values in groups.values())
