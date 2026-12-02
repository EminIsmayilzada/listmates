import { isApiError } from '@/lib/api'

/** The message for one field of a VALIDATION_ERROR, if the server sent one. */
export function fieldError(error: unknown, field: string): string | undefined {
  if (!isApiError(error, 'VALIDATION_ERROR')) return undefined
  return error.details?.find((detail) => detail.field === field)?.message
}
