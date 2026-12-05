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
  socialLinks: SocialLinks
  emailOptOut: boolean
  googleReconnectNeeded: boolean
  /** A Google Calendar token is stored and Google has not refused it (issues #14, #15). */
  calendarConnected: boolean
  currentStreak: number
  longestStreak: number
  createdAt: string
}

/** Links on a profile; each an https URL. Only the ones the user set are there. */
export type SocialLinks = Partial<Record<'instagram' | 'tiktok' | 'facebook' | 'website', string>>

/** How the signed-in user follows someone: not at all, asked (waiting), or accepted. */
export type FollowStatus = 'none' | 'pending' | 'following'

/** GET /users/{id}. Never anyone else's email or Google tokens. */
export type UserProfile = {
  id: string
  name: string
  avatarUrl: string | null
  bio: string
  socialLinks: SocialLinks
  followerCount: number
  followingCount: number
  followStatus: FollowStatus
  isMe: boolean
}

/** A person in search results (GET /users?search=). */
export type PersonResult = {
  id: string
  name: string
  avatarUrl: string | null
  followStatus: FollowStatus
}

/** Someone next to a follow: followers, following, follow requests. `since` is when they asked or were accepted. */
export type PersonSince = {
  id: string
  name: string
  avatarUrl: string | null
  since: string
}

/** The few public facts shown next to a name (list owners, comment authors). */
export type Person = {
  id: string
  name: string
  avatarUrl: string | null
}

export type Item = {
  id: string
  text: string
  done: boolean
  dueDate: string | null // YYYY-MM-DD
  repeatDaily: boolean
  /** Days (YYYY-MM-DD, Baku time) a daily task was not done. Read-only: set by the nightly job. */
  missedOn: string[]
  /** Only on someone else's list: whether you may nudge its owner about this task now (issue #10). */
  canNudge?: boolean
  /** Group lists only: the members this task is assigned to (user IDs). Issue #12. */
  assignees?: string[]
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

/** How one letter of a guess did, decided by the server (backend/app/games/words.py). */
export type LetterResult = 'correct' | 'present' | 'absent'

export type WordGuess = { word: string; result: LetterResult[] }

/** GET /games/word/today and POST /games/word/guess. `answer` and `score` are null until the game is over. */
export type WordGame = {
  date: string // YYYY-MM-DD, Baku time
  length: number
  maxGuesses: number
  guesses: WordGuess[]
  finished: boolean
  solved: boolean
  answer: string | null
  score: number | null
  streak: { current: number; longest: number }
}

/** GET /games/sudoku/today. The solution never leaves the server; score is null until solved. */
export type SudokuGame = {
  date: string // YYYY-MM-DD, Baku time
  /** 81 numbers, row by row, 0 = empty. The non-zero ones are the givens. */
  puzzle: number[]
  finished: boolean
  solved: boolean
  checks: number
  score: number | null
  streak: { current: number; longest: number }
}

/** POST /games/sudoku/check */
export type SudokuCheck = {
  /** Indexes (0-80) of filled cells that are wrong. Empty cells are never wrong. */
  wrongCells: number[]
  solved: boolean
  checks: number
}

/** GET /games/word/leaderboard: you and the people you follow. Never anyone's guesses. */
export type LeaderboardRow = {
  userId: string
  name: string
  avatarUrl: string | null
  played: boolean
  finished: boolean
  solved: boolean
  guessesUsed: number
  score: number | null
  currentStreak: number
  isMe: boolean
  canRemind: boolean
}

/** GET /me/tasks/today: undone tasks due today or repeating daily. */
export type TodayTask = {
  listId: string
  listTitle: string
  itemId: string
  text: string
  dueDate: string | null
  repeatDaily: boolean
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

/** GET /feed: a friend's Public or Network list with its owner (null if the account is gone). */
export type FeedList = TodoList & { owner: Person | null }

/** One emoji on a list or task: how many added it, and whether you did. */
export type ReactionCount = { emoji: string; count: number; reacted: boolean }

/** GET /lists/{id}/reactions. Only emojis used at least once are listed. */
export type ListReactions = {
  list: ReactionCount[]
  items: Record<string, ReactionCount[]>
}

/** GET /lists/{id}/comments. author is null if the account was deleted. */
export type ListComment = {
  id: string
  listId: string
  itemId: string | null
  text: string
  author: Person | null
  createdAt: string
}

/** GET /notifications (issue #11). `link` is where clicking it goes: an app path or a meeting's https URL. */
export type AppNotification = {
  id: string
  type: string
  text: string
  read: boolean
  actor: Person | null
  listId: string | null
  itemId: string | null
  groupId: string | null
  link: string | null
  createdAt: string
}

/** GET /groups (issue #12). memberIds always starts with the leader. */
export type Group = {
  id: string
  name: string
  leaderId: string
  memberIds: string[]
  memberCount: number
  isLeader: boolean
  createdAt: string
}

export type GroupMember = Person & { isLeader: boolean }

/** GET /groups/{id}: the group with its members (leader first) and its group lists. */
export type GroupDetails = Group & { members: GroupMember[]; lists: TodoList[] }

/** GET /me/tasks (issue #13): an undone task of yours, or a group task assigned to you. */
export type MyTask = {
  listId: string
  listTitle: string
  groupId: string | null
  groupName: string | null
  itemId: string
  text: string
  dueDate: string | null
  repeatDaily: boolean
  assignees: string[]
}

/** POST /groups/{id}/meetings (issue #15): the Google Calendar event with its Meet room. */
export type Meeting = {
  eventId: string
  /** null when Google hasn't made the Meet room yet; htmlLink still opens the event. */
  meetLink: string | null
  htmlLink: string | null
  /** ISO times with the Baku offset, e.g. "2026-12-20T15:00:00+04:00". */
  start: string
  end: string
}
