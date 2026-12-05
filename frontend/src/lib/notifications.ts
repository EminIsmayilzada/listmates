// The notifications bell (issue #11). Backend: app/routes/notifications.py.
import { api } from '@/lib/api'
import type { AppNotification } from '@/lib/types'

export const UNREAD_KEY = ['notifications', 'unread'] as const
export const NOTIFICATIONS_KEY = ['notifications', 'recent'] as const

/** How often the bell asks for the unread count. */
export const UNREAD_POLL_MS = 30_000
/** How many notifications the dropdown shows. */
export const RECENT_COUNT = 10

export async function fetchUnreadCount() {
  const { unread } = await api.get<{ unread: number }>('/notifications/unread-count')
  return unread
}

export function fetchRecentNotifications() {
  return api.get<AppNotification[]>(`/notifications?perPage=${RECENT_COUNT}`)
}

export function markNotificationRead(id: string) {
  return api.post<AppNotification>(`/notifications/${id}/read`)
}

export function markAllNotificationsRead() {
  return api.post<{ updated: number }>('/notifications/read-all')
}

/**
 * Where a notification's link goes in this app. The server writes a few paths the frontend names
 * differently (/users/:id is /u/:id, follow requests have their own page). null: nothing to open.
 */
export function appLink(link: string | null): { href: string; external: boolean } | null {
  if (!link) return null
  if (link.startsWith('https://')) return { href: link, external: true }
  if (!link.startsWith('/')) return null
  if (link.startsWith('/profile?tab=requests')) return { href: '/follow-requests', external: false }
  const user = /^\/users\/([^/?#]+)/.exec(link)
  if (user) return { href: `/u/${user[1]}`, external: false }
  return { href: link, external: false }
}
