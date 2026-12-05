// Monthly report requests (backend/app/routes/reports.py) and month helpers.
// Months are "YYYY-MM" strings in Baku time, like the backend.
import { api, apiRequest } from '@/lib/api'
import { today } from '@/lib/dates'
import type { MonthlyReport } from '@/lib/types'

export const REPORTS_KEY = ['reports'] as const
export const reportKey = (month: string) => [...REPORTS_KEY, month] as const

export function fetchReport(month: string) {
  return api.get<MonthlyReport>(`/reports/${month}`)
}

/** Make (or remake) the report for `month`. Returns the report and the server's message. */
export function generateReport(month: string) {
  return apiRequest<MonthlyReport>(`/reports/generate?month=${month}`, { method: 'POST' })
}

/**
 * Email the report for `month` to yourself. Returns the server's message ("Report for ... sent to ...").
 * EMAIL_OPTED_OUT (409): emails are off in Settings. EMAIL_UNAVAILABLE (503): Gmail is down or not set up.
 */
export function emailReport(month: string) {
  return apiRequest<{ month: string; sentTo: string }>(`/reports/${month}/email`, { method: 'POST' })
}

/** The month it is now in Baku, e.g. "2026-12". */
export function currentMonth(): string {
  return today().slice(0, 7)
}

export function previousMonth(month: string): string {
  const [year, number] = month.split('-').map(Number)
  return number === 1 ? `${year - 1}-12` : `${year}-${String(number - 1).padStart(2, '0')}`
}

/** The `count` finished months before this one, newest first: last month comes first. */
export function recentMonths(count = 6): string[] {
  const months = [previousMonth(currentMonth())]
  while (months.length < count) months.push(previousMonth(months[months.length - 1]))
  return months
}

function monthDate(month: string): Date {
  const [year, number] = month.split('-').map(Number)
  return new Date(Date.UTC(year, number - 1, 1))
}

const MONTH_YEAR = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const MONTH_ONLY = new Intl.DateTimeFormat('en-US', { month: 'long', timeZone: 'UTC' })

/** "November 2026" */
export function monthLabel(month: string): string {
  return MONTH_YEAR.format(monthDate(month))
}

/** "November" */
export function monthName(month: string): string {
  return MONTH_ONLY.format(monthDate(month))
}
