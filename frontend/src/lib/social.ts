// What people do on a list they can see: comments (#8), emoji reactions (#9) and nudges (#10).
// Backend: app/routes/social.py. Someone else's Personal list can't get comments or reactions (403).
import { api } from '@/lib/api'
import type { ListComment, ListReactions, ReactionCount } from '@/lib/types'

// The only emojis the server accepts (backend/app/validation.py), in the order it lists them.
/** Reactions on a whole list: cheering. */
export const LIST_REACTION_EMOJIS = ['👍', '❤️', '🔥', '👏', '😂', '💪'] as const
/** Reactions on a task: cheering when it's done, friendly teasing while it isn't. */
export const TASK_REACTION_EMOJIS = ['🔥', '👏', '💪', '👀', '🐌', '💀'] as const

/** The reaction set for the list (itemId null) or one of its tasks. */
export function reactionEmojis(itemId: string | null): readonly string[] {
  return itemId ? TASK_REACTION_EMOJIS : LIST_REACTION_EMOJIS
}

/** What you can send with a nudge, with a label for its tooltip and screen readers. */
export const NUDGE_EMOJIS = [
  { emoji: '💀', label: 'This task is dead' },
  { emoji: '🪦', label: 'RIP this task' },
  { emoji: '🫵', label: 'Yes, you' },
  { emoji: '🐌', label: 'Slowpoke' },
  { emoji: '😶‍🌫️', label: 'Where did you go?' },
  { emoji: '🤮', label: 'Still not done? Ew' },
] as const

export const MAX_COMMENT_LENGTH = 500

export const reactionsKey = (listId: string) => ['lists', 'detail', listId, 'reactions'] as const
export const commentsKey = (listId: string) => ['lists', 'detail', listId, 'comments'] as const

export function fetchReactions(listId: string) {
  return api.get<ListReactions>(`/lists/${listId}/reactions`)
}

/** Add (on) or remove (off) your reaction to the list, or to one task. Returns the new count. */
export function setReaction(listId: string, emoji: string, on: boolean, itemId: string | null) {
  const query = itemId ? `?itemId=${encodeURIComponent(itemId)}` : ''
  const path = `/lists/${listId}/reactions/${encodeURIComponent(emoji)}${query}`
  return (on ? api.put<ReactionCount>(path) : api.delete<ReactionCount>(path))
}

export function fetchComments(listId: string) {
  return api.get<ListComment[]>(`/lists/${listId}/comments`)
}

export function addComment(listId: string, text: string) {
  return api.post<ListComment>(`/lists/${listId}/comments`, { text })
}

/** Its author or the list's owner can delete a comment. */
export function deleteComment(listId: string, commentId: string) {
  return api.delete(`/lists/${listId}/comments/${commentId}`)
}

/**
 * Remind a friend about a daily task they missed yesterday or today, with one of NUDGE_EMOJIS
 * (it shows in their notification and email). Once per task per day.
 */
export function nudgeTask(listId: string, itemId: string, emoji: string) {
  return api.post<{ listId: string; itemId: string; toId: string; emoji: string | null; canNudge: false }>(
    `/lists/${listId}/items/${itemId}/nudge`,
    { emoji },
  )
}

/**
 * The reactions after you toggle one emoji, before the server answers (optimistic update).
 * Emojis nobody uses any more drop out, like in the server's answer.
 */
export function toggledReactions(reactions: ListReactions, emoji: string, itemId: string | null): ListReactions {
  const current = itemId ? (reactions.items[itemId] ?? []) : reactions.list
  const found = current.find((entry) => entry.emoji === emoji)
  let next: ReactionCount[]
  if (found) {
    const count = found.count + (found.reacted ? -1 : 1)
    next = current
      .map((entry) => (entry.emoji === emoji ? { emoji, count, reacted: !found.reacted } : entry))
      .filter((entry) => entry.count > 0)
  } else {
    next = [...current, { emoji, count: 1, reacted: true }]
  }
  const order = reactionEmojis(itemId)
  next.sort((a, b) => order.indexOf(a.emoji) - order.indexOf(b.emoji))
  return itemId ? { ...reactions, items: { ...reactions.items, [itemId]: next } } : { ...reactions, list: next }
}
