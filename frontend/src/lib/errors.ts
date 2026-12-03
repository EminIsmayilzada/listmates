import { isApiError } from '@/lib/api'

/** A message to show for any error: the server's message for an ApiError, else a generic one. */
export function errorMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (isApiError(error)) return error.message
  return fallback
}

/** The message for one field of a VALIDATION_ERROR, if the server sent one. */
export function fieldError(error: unknown, field: string): string | undefined {
  if (!isApiError(error, 'VALIDATION_ERROR')) return undefined
  return error.details?.find((detail) => detail.field === field)?.message
}
