// Connect and disconnect Google Calendar (issues #14, #15).
// Backend: app/routes/auth.py (GET /auth/google/calendar/connect) and app/routes/tasks.py
// (POST /me/calendar/disconnect).
//
// Sign-in asks Google only for your name, email and picture. Calendar is a separate step because
// Google shows "Google hasn't verified this app" for it (our Google app is not verified).
import { API_BASE, api } from '@/lib/api'
import type { CurrentUser } from '@/lib/types'

/** Opening this URL (a full page load) starts Connect Google Calendar; Google then sends the
 *  browser back to `next` with ?calendar=connected, denied, wrong_account or failed. */
export function calendarConnectUrl(next: string = '/settings'): string {
  return `${API_BASE}/auth/google/calendar/connect?next=${encodeURIComponent(next)}`
}

/** The current page, to come back to after Google. The path only: the server accepts nothing else. */
export function currentPath(): string {
  return window.location.pathname
}

export const UNVERIFIED_APP_HINT =
  "Google will show “Google hasn't verified this app”: click Advanced, then Go to ListMates, and tick Calendar."

/** Forgets the stored Google token; events already in the calendar stay. Returns your account. */
export function disconnectCalendar() {
  return api.post<CurrentUser>('/me/calendar/disconnect')
}

export type CalendarOutcome = 'connected' | 'denied' | 'wrong_account' | 'failed'

export const CALENDAR_PARAM = 'calendar'

export function isCalendarOutcome(value: string | null): value is CalendarOutcome {
  return value === 'connected' || value === 'denied' || value === 'wrong_account' || value === 'failed'
}

// "Connect Google Calendar to see this task in your calendar" is shown at most once per browser.
const PROMPTED_KEY = 'listmates.calendarPromptShown'
let promptedThisVisit = false // when localStorage can't be used (private mode, blocked storage)

/** True the first time only; remembers that the prompt was shown. */
export function takeCalendarPrompt(): boolean {
  if (promptedThisVisit) return false
  promptedThisVisit = true
  try {
    if (localStorage.getItem(PROMPTED_KEY)) return false
    localStorage.setItem(PROMPTED_KEY, '1')
  } catch {
    // Storage is blocked: promptedThisVisit still keeps it to once until the page is reloaded.
  }
  return true
}
