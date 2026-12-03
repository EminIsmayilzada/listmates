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
