// Profiles, settings and people search (issue #6). Backend: app/routes/users.py and app/routes/tasks.py.
import { api } from '@/lib/api'
import type { CurrentUser, PersonResult, SocialLinks, TodoList, UserProfile } from '@/lib/types'

export const MAX_BIO_LENGTH = 160
export const MAX_SEARCH_LENGTH = 50

/** Everything cached about one user starts with this, so one invalidate refreshes it all. */
export const userKey = (id: string) => ['users', id] as const
export const profileKey = (id: string) => ['users', id, 'profile'] as const
export const publicListsKey = (id: string) => ['users', id, 'public-lists'] as const
export const searchKey = (text: string) => ['users', 'search', text] as const

export const SOCIAL_LINKS: { key: keyof SocialLinks; label: string; placeholder: string }[] = [
  { key: 'instagram', label: 'Instagram', placeholder: 'https://instagram.com/yourname' },
  { key: 'tiktok', label: 'TikTok', placeholder: 'https://tiktok.com/@yourname' },
  { key: 'facebook', label: 'Facebook', placeholder: 'https://facebook.com/yourname' },
  { key: 'website', label: 'Website', placeholder: 'https://example.com' },
]

export function fetchProfile(id: string) {
  return api.get<UserProfile>(`/users/${encodeURIComponent(id)}`)
}

/** At most 4: the Public lists anyone signed in can open. */
export function fetchPublicLists(id: string) {
  return api.get<TodoList[]>(`/users/${encodeURIComponent(id)}/public-lists`)
}

/** People whose name contains the text (1-50 characters), at most 20, never yourself. */
export function searchPeople(text: string) {
  return api.get<PersonResult[]>(`/users?search=${encodeURIComponent(text)}`)
}

export type ProfileChanges = {
  bio?: string
  /** Replaces all links; a missing or empty one is removed. */
  socialLinks?: SocialLinks
  /** true: no emails from ListMates. */
  emailOptOut?: boolean
}

/** PATCH /me; returns your whole account, like GET /auth/me. */
export function updateProfile(changes: ProfileChanges) {
  return api.patch<CurrentUser>('/me', changes)
}
