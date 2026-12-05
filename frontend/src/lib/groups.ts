// Groups (issue #12): a leader and some of their followers who share group lists.
// Backend: app/routes/groups.py. Only members see a group (anyone else gets 404).
import { api } from '@/lib/api'
import type { Group, GroupDetails } from '@/lib/types'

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
