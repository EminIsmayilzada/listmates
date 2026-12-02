import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { listKey, MY_LISTS_KEY, saveItems } from '@/lib/lists'
import type { Item, TodoList } from '@/lib/types'

type Saved = { saved: TodoList; sentIds: string[] }

/**
 * Change a list's tasks: add, edit, check off, delete, reorder.
 *
 * Each change shows at once (optimistic), then saves. Saves of one list run one after another
 * (TanStack Query "scope"), and each sends the whole list as it is on screen when its turn
 * comes, so quick clicks never undo each other.
 *
 * A new task has a temporary id (tmp_...) until the server answers with its real item_... id.
 * That id is put on screen before the next save starts, so a task is never created twice.
 */
export function useListItems(listId: string) {
  const queryClient = useQueryClient()
  const key = listKey(listId)
  const mutationKey = ['list-items', listId]

  const mutation = useMutation<Saved, Error, (items: Item[]) => Item[]>({
    mutationKey,
    scope: { id: `list-items-${listId}` },

    onMutate: async (change) => {
      await queryClient.cancelQueries({ queryKey: key })
      queryClient.setQueryData<TodoList>(key, (list) => list && { ...list, items: change(list.items) })
    },

    mutationFn: async () => {
      const list = queryClient.getQueryData<TodoList>(key)
      if (!list) throw new Error('The list is not loaded.')
      return { saved: await saveItems(list, list.items), sentIds: list.items.map((item) => item.id) }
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
      void queryClient.invalidateQueries({ queryKey: MY_LISTS_KEY }) // task counts on My lists
    },

    onError: (error) => {
      toast.error(`Couldn't save your tasks: ${error.message}`)
      void queryClient.invalidateQueries({ queryKey: key }) // show what the server has
    },
  })

  const change = (fn: (items: Item[]) => Item[]) => mutation.mutate(fn)

  return {
    isSaving: useIsMutating({ mutationKey }) > 0,
    addItem: (text: string) =>
      change((items) => [
        ...items,
        { id: `tmp_${crypto.randomUUID()}`, text, done: false, dueDate: null, repeatDaily: false },
      ]),
    editItem: (id: string, changes: Partial<Omit<Item, 'id'>>) =>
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
