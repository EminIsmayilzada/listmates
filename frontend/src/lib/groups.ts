// Groups (issue #12): a leader and some of their followers who share group lists.
// Backend: app/routes/groups.py. Only members see a group (anyone else gets 404).
import { api } from '@/lib/api'
import type { Group, GroupDetails, Meeting } from '@/lib/types'

export const GROUPS_KEY = ['groups'] as const
export const groupKey = (id: string) => ['groups', id] as const

export const MAX_GROUP_NAME = 60

export function fetchGroups() {
  return api.get<Group[]>('/groups')
}

export function fetchGroup(id: string) {
  return api.get<GroupDetails>(`/groups/${encodeURIComponent(id)}`)
}

/** memberIds: people who follow you (accepted). You are added as the leader. */
export function createGroup(fields: { name: string; memberIds: string[] }) {
  return api.post<GroupDetails>('/groups', fields)
}

export const MEETING_TITLE_MIN = 3
export const MEETING_TITLE_MAX = 80
/** Minutes a meeting can last (the server allows 15-240). */
export const MEETING_DURATIONS = [15, 30, 45, 60, 90, 120, 180, 240] as const

/**
 * Schedule a Google Meet meeting in your own Google Calendar; Google emails every member an invitation.
 * start is Baku time, "YYYY-MM-DDTHH:MM". 409 CALENDAR_NOT_CONNECTED: connect Google Calendar first;
 * 409 GOOGLE_RECONNECT_NEEDED: Google refused the stored token, so connect it again.
 */
export function scheduleMeeting(groupId: string, fields: { title: string; start: string; durationMinutes: number }) {
  return api.post<Meeting>(`/groups/${encodeURIComponent(groupId)}/meetings`, fields)
}
