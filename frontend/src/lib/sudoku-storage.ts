// The Sudoku board in progress is kept in localStorage, one entry per user and day, so a refresh
// doesn't lose it. The server only sees the board when "Check" is pressed. Storage can be full or
// blocked (private mode), so every access is wrapped in try/catch and simply does nothing then.

const PREFIX = 'listmates:sudoku:'

function keyFor(userId: string, date: string) {
  return `${PREFIX}${userId}:${date}`
}

/** The saved board, if there is one that fits this puzzle (81 numbers 0-9, the givens kept). */
export function loadBoard(userId: string, date: string, puzzle: number[]): number[] | null {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(keyFor(userId, date)) ?? 'null')
    const fits =
      Array.isArray(saved) &&
      saved.length === 81 &&
      saved.every((value, index) => Number.isInteger(value) && value >= 0 && value <= 9 && (!puzzle[index] || value === puzzle[index]))
    return fits ? (saved as number[]) : null
  } catch {
    return null
  }
}

/** Save the board, and forget this user's boards of other days. */
export function saveBoard(userId: string, date: string, board: number[]) {
  try {
    const key = keyFor(userId, date)
    localStorage.setItem(key, JSON.stringify(board))
    const mine = `${PREFIX}${userId}:`
    for (let index = localStorage.length - 1; index >= 0; index--) {
      const other = localStorage.key(index)
      if (other && other.startsWith(mine) && other !== key) localStorage.removeItem(other)
    }
  } catch {
    // Not saved: the board still works, it just won't survive a refresh.
  }
}
