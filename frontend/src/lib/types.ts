// Shapes of the data the API returns (see backend/app/store.py).

export type Visibility = 'personal' | 'network' | 'public' | 'group'

/** The signed-in user's own account, from GET /auth/me. */
export type CurrentUser = {
  id: string
  name: string
  email: string
  role: 'user' | 'admin'
  avatarUrl: string | null
  bio: string
  socialLinks: Record<string, string>
  emailOptOut: boolean
  googleReconnectNeeded: boolean
  currentStreak: number
  longestStreak: number
  createdAt: string
}

export type Item = {
  id: string
  text: string
  done: boolean
  dueDate: string | null // YYYY-MM-DD
  repeatDaily: boolean
  /** Days (YYYY-MM-DD, Baku time) a daily task was not done. Read-only: set by the nightly job. */
  missedOn: string[]
}

/** POST /lists/{id}/items/{itemId}/break-into-steps: AI suggestions. Nothing is saved until the owner adds them. */
export type StepsSuggestion = {
  listId: string
  itemId: string
  task: string
  steps: string[]
}

/** One month's numbers, computed by the backend from activity_events (backend/app/report_stats.py). */
export type MonthStats = {
  month: string // YYYY-MM, Baku time
  tasksCreated: number
  tasksCompleted: number
  tasksMissed: number
  /** completed / (completed + missed), 0-100; null when nothing was completed or missed. */
  completionRate: number | null
  activeDays: number
  bestStreak: number
  bestWeekday: string | null // "Monday" ... "Sunday"
  bestHour: number | null // 0-23, Baku time
  nudgesReceived: number
  nudgedCompletedWithin24h: number
  gameDaysPlayed: number
  gamesSolved: number
}

export type ReportStats = MonthStats & {
  /** Tasks completed on each weekday, Monday first. */
  completedByWeekday: number[]
  /** The same numbers for the month before. */
  previous: MonthStats
}

/** The AI part of a report; it only puts the numbers above into words. */
export type ReportAi = {
  headline: string
  observations: string[]
  comparison: string
  tips: string[]
}

/** GET /reports/{month}. `ai` is null when the AI was unavailable while the report was made. */
export type MonthlyReport = {
  month: string
  stats: ReportStats
  ai: ReportAi | null
  text: string
  createdAt: string
  updatedAt: string
}

export type TodoList = {
  id: string
  ownerId: string
  title: string
  description: string
  visibility: Visibility
  groupId: string | null
  items: Item[]
  /** BlockNote editor blocks. Saved with PUT /lists/{id}/notes. */
  notes: unknown[]
  createdAt: string
  updatedAt: string
}
