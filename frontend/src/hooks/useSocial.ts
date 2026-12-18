import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { isApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { listKey } from '@/lib/lists'
import {
  addComment,
  commentsKey,
  deleteComment,
  fetchComments,
  fetchReactions,
  nudgeTask,
  reactionsKey,
  setReaction,
  toggledReactions,
} from '@/lib/social'
import type { ListComment, ListReactions, TodoList } from '@/lib/types'

/** Reactions on the list and its tasks. Off for lists that can't get them (others' Personal lists). */
export function useReactions(listId: string, enabled: boolean) {
  return useQuery({ queryKey: reactionsKey(listId), queryFn: () => fetchReactions(listId), enabled })
}

/** Add or remove one of your reactions. The count changes at once; it goes back if the save fails. */
export function useToggleReaction(listId: string) {
  const queryClient = useQueryClient()
  const key = reactionsKey(listId)
  return useMutation({
    mutationFn: ({ emoji, itemId, on }: { emoji: string; itemId: string | null; on: boolean }) =>
      setReaction(listId, emoji, on, itemId),
    onMutate: async ({ emoji, itemId }) => {
      await queryClient.cancelQueries({ queryKey: key })
      const previous = queryClient.getQueryData<ListReactions>(key)
      if (previous) queryClient.setQueryData(key, toggledReactions(previous, emoji, itemId))
      return { previous }
    },
    onError: (error, _vars, context) => {
      queryClient.setQueryData(key, context?.previous)
      toast.error(`Couldn't save your reaction: ${errorMessage(error)}`)
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: key }),
  })
}

export function useComments(listId: string, enabled: boolean) {
  return useQuery({ queryKey: commentsKey(listId), queryFn: () => fetchComments(listId), enabled })
}

export function useAddComment(listId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (text: string) => addComment(listId, text),
    onSuccess: (comment) => {
      queryClient.setQueryData<ListComment[]>(commentsKey(listId), (comments) => [...(comments ?? []), comment])
    },
  })
}

export function useDeleteComment(listId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (commentId: string) => deleteComment(listId, commentId),
    onSuccess: (_data, commentId) => {
      queryClient.setQueryData<ListComment[]>(commentsKey(listId), (comments) =>
        comments?.filter((comment) => comment.id !== commentId),
      )
      toast.success('Comment deleted')
    },
    onError: (error, commentId) => {
      // Already gone (deleted in another tab): drop it here too.
      if (isApiError(error, 'COMMENT_NOT_FOUND')) {
        queryClient.setQueryData<ListComment[]>(commentsKey(listId), (comments) =>
          comments?.filter((comment) => comment.id !== commentId),
        )
        return
      }
      toast.error(`Couldn't delete the comment: ${errorMessage(error)}`)
    },
  })
}

/** Nudge the owner about a missed daily task; afterwards the task can't be nudged again today. */
export function useNudge(listId: string) {
  const queryClient = useQueryClient()
  function markNudged(itemId: string) {
    queryClient.setQueryData<TodoList>(listKey(listId), (list) =>
      list && { ...list, items: list.items.map((item) => (item.id === itemId ? { ...item, canNudge: false } : item)) },
    )
  }
  return useMutation({
    mutationFn: ({ itemId, emoji }: { itemId: string; emoji: string }) => nudgeTask(listId, itemId, emoji),
    onSuccess: (_data, { itemId, emoji }) => {
      markNudged(itemId)
      toast.success(`Nudge sent ${emoji}`)
    },
    onError: (error, { itemId }) => {
      if (isApiError(error, 'NUDGE_ALREADY_SENT')) {
        markNudged(itemId)
        toast.info(error.message)
      } else {
        toast.error(`Couldn't send the nudge: ${errorMessage(error)}`)
      }
    },
  })
}
