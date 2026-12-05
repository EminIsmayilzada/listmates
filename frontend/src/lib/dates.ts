// Task dates are plain days ("2026-12-05"), counted in Baku time like the backend's nightly job.
import { format, formatDistanceToNowStrict, parse } from 'date-fns'

const BAKU_DAY = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Baku',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
}) // en-CA writes dates as YYYY-MM-DD

/** Today in Baku, e.g. "2026-12-02". */
export function today(): string {
  return BAKU_DAY.format(new Date())
}

/** The day `days` after `day` (negative for earlier). */
export function addDays(day: string, days: number): string {
  const date = toDate(day)
  date.setDate(date.getDate() + days)
  return toDay(date)
}

/** "2026-12-05" as a local Date at midnight (for the calendar). */
export function toDate(day: string): Date {
  return parse(day, 'yyyy-MM-dd', new Date())
}

export function toDay(date: Date): string {
  return format(date, 'yyyy-MM-dd')
}

/** "today", "tomorrow", "yesterday", "Fri, Dec 5", or "Dec 5, 2027" in another year. */
export function describeDay(day: string): string {
  const now = today()
  if (day === now) return 'today'
  if (day === addDays(now, 1)) return 'tomorrow'
  if (day === addDays(now, -1)) return 'yesterday'
  return format(toDate(day), day.slice(0, 4) === now.slice(0, 4) ? 'EEE, MMM d' : 'MMM d, yyyy')
}

/** An API time (ISO, UTC) as "5 minutes ago"; "just now" under a minute. */
export function timeAgo(iso: string): string {
  const date = new Date(iso)
  if (Date.now() - date.getTime() < 60_000) return 'just now'
  return formatDistanceToNowStrict(date, { addSuffix: true })
}
