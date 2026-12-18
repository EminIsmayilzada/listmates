// List requests (backend/app/routes/lists.py) and the query keys that cache them.
import { api } from '@/lib/api'
import type { TodoList, Visibility } from '@/lib/types'

export const MY_LISTS_KEY = ['lists', 'mine'] as const
export const listKey = (id: string) => ['lists', 'detail', id] as const

/** The server's limit (409 PUBLIC_LIST_LIMIT_REACHED above it). */
export const PUBLIC_LIST_LIMIT = 4

/** The colour of the 4px strip on top of a list card (frontend/DESIGN.md). Decoration only, no text on it. */
export const VISIBILITY_STRIPS: Record<Visibility, string> = {
  personal: 'bg-teal-bright',
  network: 'bg-teal-light',
  public: 'bg-coral-light',
  group: 'bg-coral-bright',
}

export type NewList = {
  title: string
  description: string
  visibility: Visibility
  groupId?: string | null
}

/** My lists in the order I chose. 50 is the largest page the API allows. */
export function fetchMyLists() {
  return api.get<TodoList[]>('/lists?perPage=50')
}

export function createList(fields: NewList) {
  return api.post<TodoList>('/lists', withoutEmptyGroup(fields))
}

/** Item IDs the server made look like item_1001; our temporary ones (tmp_...) are left out. */
export const SERVER_ITEM_ID = /^item_[0-9]+$/

/**
 * Save the list as it is. PUT replaces the whole list, so every field and every task is sent
 * (tasks with their id, to keep it). Notes are left out, so the server keeps them; missedOn is
 * read-only and left out too. Assignees are sent only for group lists (other lists can't have any).
 */
export function saveList(list: TodoList) {
  const group = list.visibility === 'group'
  return api.put<TodoList>(`/lists/${list.id}`, withoutEmptyGroup({
    title: list.title,
    description: list.description,
    visibility: list.visibility,
    groupId: list.groupId,
    items: list.items.map(({ id, text, done, dueDate, repeatDaily, assignees }) => ({
      ...(SERVER_ITEM_ID.test(id) ? { id } : {}),
      text,
      done,
      dueDate,
      repeatDaily,
      ...(group ? { assignees: assignees ?? [] } : {}),
    })),
  }))
}

export function replaceList(list: TodoList, changes: Partial<NewList>) {
  return saveList({ ...list, ...changes })
}

export function fetchList(id: string) {
  return api.get<TodoList>(`/lists/${id}`)
}

export function saveNotes(listId: string, notes: unknown[], options?: { keepalive?: boolean }) {
  return api.put<TodoList>(`/lists/${listId}/notes`, { notes }, options)
}

/** The server allows at most 50 tasks of 1-120 characters. */
export const MAX_ITEMS = 50
export const MAX_ITEM_TEXT = 120

export function deleteList(id: string) {
  return api.delete<null>(`/lists/${id}`)
}

/** Save the order of all my lists; listIds must contain each of them exactly once. */
export function reorderLists(listIds: string[]) {
  return api.put<TodoList[]>('/lists/order', { listIds })
}

// The API rejects groupId unless visibility is "group".
function withoutEmptyGroup<T extends { visibility: Visibility; groupId?: string | null }>(body: T) {
  if (body.visibility === 'group') return body
  const { groupId: _groupId, ...rest } = body
  return rest
}

export const VISIBILITY_LABELS: Record<Visibility, string> = {
  personal: 'Personal',
  network: 'Network',
  public: 'Public',
  group: 'Group',
}

/** One line under each choice of "Who can see this list". */
export const VISIBILITY_HINTS: Record<Visibility, string> = {
  personal: 'Only you.',
  network: 'You and the followers you accepted.',
  public: `Anyone, and it shows on your profile (at most ${PUBLIC_LIST_LIMIT}).`,
  group: 'The members of the group.',
}
