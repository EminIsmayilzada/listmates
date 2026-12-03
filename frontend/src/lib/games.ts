// Daily games and today's tasks (backend/app/routes/games.py and tasks.py).
import { api } from '@/lib/api'
import type { LeaderboardRow, TodayTask, WordGame } from '@/lib/types'

export const WORD_TODAY_KEY = ['games', 'word', 'today'] as const
export const LEADERBOARD_KEY = ['games', 'word', 'leaderboard'] as const
export const TODAY_TASKS_KEY = ['me', 'tasks', 'today'] as const

export function fetchWordToday() {
  return api.get<WordGame>('/games/word/today')
}

/** The server checks the guess (length, word list) and colours it; the answer stays on the server. */
export function sendGuess(guess: string) {
  return api.post<WordGame>('/games/word/guess', { guess })
}

export function fetchLeaderboard() {
  return api.get<LeaderboardRow[]>('/games/word/leaderboard')
}

export function remindPlayer(userId: string) {
  return api.post<{ userId: string; name: string }>(`/games/remind/${encodeURIComponent(userId)}`)
}

export function fetchTodayTasks() {
  return api.get<TodayTask[]>('/me/tasks/today')
}
