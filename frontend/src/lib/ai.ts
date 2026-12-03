// AI helper requests (backend/app/routes/ai.py).
import { api } from '@/lib/api'
import type { StepsSuggestion } from '@/lib/types'

/** Ask the AI to split a saved task into 3-7 steps. Only the list's owner may ask; nothing is saved. */
export function breakIntoSteps(listId: string, itemId: string) {
  return api.post<StepsSuggestion>(`/lists/${listId}/items/${itemId}/break-into-steps`)
}
