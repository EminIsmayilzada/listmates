// Profiles, settings and people search (issue #6), following and the friends feed (issue #7).
// Backend: app/routes/users.py, app/routes/tasks.py (/me) and app/routes/feed.py.
import { api, apiRequest } from '@/lib/api'
import type {
  CurrentUser,
  FeedList,
  PersonResult,
  PersonSince,
  SocialLinks,
  TodoList,
  UserProfile,
} from '@/lib/types'

export const MAX_BIO_LENGTH = 160
export const MAX_SEARCH_LENGTH = 50

/** Everything cached about one user starts with this, so one invalidate refreshes it all. */
export const userKey = (id: string) => ['users', id] as const
export const profileKey = (id: string) => ['users', id, 'profile'] as const
export const publicListsKey = (id: string) => ['users', id, 'public-lists'] as const
export const searchKey = (text: string) => ['users', 'search', text] as const
export const followersKey = (id: string) => ['users', id, 'followers'] as const
export const followingKey = (id: string) => ['users', id, 'following'] as const
export const FOLLOW_REQUESTS_KEY = ['me', 'follow-requests'] as const
export const FEED_KEY = ['feed'] as const
export const FEED_PAGE_SIZE = 10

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

// --- Following (issue #7) ----------------------------------------------------

/** Ask to follow someone; they have to accept. 409 FOLLOW_ALREADY_EXISTS if you already did. */
export function followUser(id: string) {
  return api.post<{ userId: string; followStatus: 'pending' }>(`/users/${encodeURIComponent(id)}/follow`)
}

/** Cancel your request, or unfollow. */
export function unfollowUser(id: string) {
  return api.delete<{ userId: string; followStatus: 'none' }>(`/users/${encodeURIComponent(id)}/follow`)
}

export function fetchFollowers(id: string) {
  return api.get<PersonSince[]>(`/users/${encodeURIComponent(id)}/followers`)
}

export function fetchFollowing(id: string) {
  return api.get<PersonSince[]>(`/users/${encodeURIComponent(id)}/following`)
}

/** People waiting for you to accept them, newest first. */
export function fetchFollowRequests() {
  return api.get<PersonSince[]>('/me/follow-requests')
}

export function acceptFollowRequest(followerId: string) {
  return api.post(`/me/follow-requests/${encodeURIComponent(followerId)}/accept`)
}

export function declineFollowRequest(followerId: string) {
  return api.post(`/me/follow-requests/${encodeURIComponent(followerId)}/decline`)
}

export type FeedPage = { lists: FeedList[]; total: number; page: number }

/** One page of the friends feed: Public and Network lists of people you follow, newest change first. */
export async function fetchFeedPage(page: number): Promise<FeedPage> {
  const result = await apiRequest<FeedList[]>(`/feed?page=${page}&perPage=${FEED_PAGE_SIZE}`)
  return { lists: result.data, total: Number(result.meta?.total ?? result.data.length), page }
}
