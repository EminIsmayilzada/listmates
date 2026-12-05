import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { isApiError } from '@/lib/api'
import { GROUPS_KEY } from '@/lib/groups'
import { listKey, MY_LISTS_KEY, saveList } from '@/lib/lists'
import { MY_TASKS_KEY } from '@/lib/tasks'
import type { Item, TodoList, Visibility } from '@/lib/types'

type Change = (list: TodoList) => TodoList
type Saved = { saved: TodoList; sentIds: string[] }

/**
 * Save changes to one list (its tasks, its visibility). Each change shows at once (optimistic),
 * then saves.
 *
 * Saves of one list run one after another (TanStack Query "scope"), and each sends the whole list
 * as it is on screen when its turn comes, so quick clicks never undo each other.
 *
 * A new task has a temporary id (tmp_...) until the server answers with its real item_... id.
 * That id is put on screen before the next save starts, so a task is never created twice.
 */
function useSaveList(listId: string, options: { quietErrorCode?: string } = {}) {
  const queryClient = useQueryClient()
  const key = listKey(listId)
  const mutationKey = ['list-save', listId]

  return useMutation<Saved, Error, Change>({
    mutationKey,
    scope: { id: `list-save-${listId}` },

    onMutate: async (change) => {
      await queryClient.cancelQueries({ queryKey: key })
      queryClient.setQueryData<TodoList>(key, (list) => list && change(list))
    },

    mutationFn: async () => {
      const list = queryClient.getQueryData<TodoList>(key)
      if (!list) throw new Error('The list is not loaded.')
      return { saved: await saveList(list), sentIds: list.items.map((item) => item.id) }
    },

    onSuccess: ({ saved, sentIds }) => {
      if (queryClient.isMutating({ mutationKey }) <= 1) {
        queryClient.setQueryData(key, saved) // nothing else waiting: the server's copy is the truth
      } else {
        // Later changes are still waiting: keep them on screen, only swap in the real ids.
        const realId = new Map(sentIds.map((id, index) => [id, saved.items[index]?.id ?? id]))
        queryClient.setQueryData<TodoList>(key, (list) =>
          list && { ...list, items: list.items.map((item) => ({ ...item, id: realId.get(item.id) ?? item.id })) },
        )
      }
      void queryClient.invalidateQueries({ queryKey: MY_LISTS_KEY }) // task counts and badges on My lists
      void queryClient.invalidateQueries({ queryKey: MY_TASKS_KEY })
    },

    onError: (error) => {
      const quiet = options.quietErrorCode !== undefined && isApiError(error, options.quietErrorCode)
      if (!quiet) toast.error(`Couldn't save: ${error.message}`)
      void queryClient.invalidateQueries({ queryKey: key }) // show what the server has
    },
  })
}

/** A new task: not done, no due date, and a temporary id until the server gives it a real one. */
function newItem(text: string): Item {
  return { id: `tmp_${crypto.randomUUID()}`, text, done: false, dueDate: null, repeatDaily: false, missedOn: [] }
}

/** Add, edit, check off, delete and reorder a list's tasks. */
export function useListItems(listId: string) {
  const mutation = useSaveList(listId)
  const change = (fn: (items: Item[]) => Item[]) => mutation.mutate((list) => ({ ...list, items: fn(list.items) }))

  return {
    isSaving: useIsMutating({ mutationKey: ['list-save', listId] }) > 0,
    addItem: (text: string) => change((items) => [...items, newItem(text)]),
    /** Add tasks right after `afterId` (at the end if that task is gone), e.g. AI-suggested steps. */
    insertItemsAfter: (afterId: string, texts: string[]) =>
      change((items) => {
        const index = items.findIndex((item) => item.id === afterId)
        const at = index < 0 ? items.length : index + 1
        return [...items.slice(0, at), ...texts.map(newItem), ...items.slice(at)]
      }),
    editItem: (id: string, changes: Partial<Omit<Item, 'id' | 'missedOn'>>) =>
      change((items) => items.map((item) => (item.id === id ? { ...item, ...changes } : item))),
    deleteItem: (id: string) => change((items) => items.filter((item) => item.id !== id)),
    moveItem: (fromId: string, toId: string) =>
      change((items) => {
        const from = items.findIndex((item) => item.id === fromId)
        const to = items.findIndex((item) => item.id === toId)
        if (from < 0 || to < 0) return items
        const next = [...items]
        next.splice(to, 0, ...next.splice(from, 1))
        return next
      }),
  }
}

/** Change who can see a list. A 5th Public list comes back as `error` (shown under the selector). */
export function useListVisibility(listId: string) {
  const queryClient = useQueryClient()
  const mutation = useSaveList(listId, { quietErrorCode: 'PUBLIC_LIST_LIMIT_REACHED' })
  return {
    setVisibility: (visibility: Visibility, groupId: string | null) =>
      mutation.mutate((list) => ({ ...list, visibility, groupId }), {
        // The list joins or leaves a group's page.
        onSuccess: () => void queryClient.invalidateQueries({ queryKey: GROUPS_KEY }),
      }),
    error: isApiError(mutation.error, 'PUBLIC_LIST_LIMIT_REACHED') ? mutation.error : null,
    reset: mutation.reset,
  }
}
