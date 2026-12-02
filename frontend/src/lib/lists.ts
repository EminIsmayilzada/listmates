// List requests (backend/app/routes/lists.py) and the query keys that cache them.
import { api } from '@/lib/api'
import type { TodoList, Visibility } from '@/lib/types'

export const MY_LISTS_KEY = ['lists', 'mine'] as const
export const listKey = (id: string) => ['lists', 'detail', id] as const

/** The server's limit (409 PUBLIC_LIST_LIMIT_REACHED above it). */
export const PUBLIC_LIST_LIMIT = 4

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

/** PUT replaces the whole list, so send every field and every item (with its id, to keep it). */
export function replaceList(list: TodoList, changes: Partial<NewList>) {
  const next = { ...list, ...changes }
  return api.put<TodoList>(`/lists/${list.id}`, withoutEmptyGroup({
    title: next.title,
    description: next.description,
    visibility: next.visibility,
    groupId: next.groupId,
    items: next.items.map(({ id, text, done, dueDate, repeatDaily }) => ({ id, text, done, dueDate, repeatDaily })),
  }))
}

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
