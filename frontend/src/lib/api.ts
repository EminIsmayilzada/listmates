// Small fetch wrapper for the ListMates API.
//
// Every backend response uses our envelope:
//   success: { success: true, message, data, meta? }
//   error:   { success: false, error: { code, message, details? } }
// This file unwraps it: callers get `data` back, or an ApiError is thrown.
//
// Paths are relative to /api/v1, e.g. api.get<List[]>('/lists').
// In development Vite proxies /api to the backend (see vite.config.ts), and
// `credentials: 'include'` sends the login cookie with every request.

export const API_BASE = '/api/v1'

export type ApiErrorDetail = {
  field?: string
  message?: string
  [key: string]: unknown
}

export class ApiError extends Error {
  /** Our error code, e.g. "PUBLIC_LIST_LIMIT_REACHED". The UI decides what to show from this. */
  readonly code: string
  /** HTTP status code; 0 when the server could not be reached. */
  readonly status: number
  /** Field errors for VALIDATION_ERROR. */
  readonly details?: ApiErrorDetail[]

  constructor(code: string, message: string, status: number, details?: ApiErrorDetail[]) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
  }
}

export function isApiError(error: unknown, code?: string): error is ApiError {
  return error instanceof ApiError && (code === undefined || error.code === code)
}

export type PageMeta = Record<string, unknown>

export type ApiResult<T> = {
  data: T
  message: string
  meta?: PageMeta
}

type Envelope<T> =
  | { success: true; message: string; data: T; meta?: PageMeta }
  | { success: false; error: { code: string; message: string; details?: ApiErrorDetail[] } }

export type RequestOptions = Omit<RequestInit, 'body'> & {
  /** A plain object is sent as JSON; FormData (file uploads) is sent as is. */
  body?: unknown
}

/** Sends a request and returns data, message and meta. Use this when you need `meta` (paged lists). */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<ApiResult<T>> {
  const { body, headers, ...rest } = options
  const requestHeaders = new Headers(headers)
  requestHeaders.set('Accept', 'application/json')

  let requestBody: BodyInit | undefined
  if (body instanceof FormData) {
    requestBody = body // the browser sets the multipart Content-Type itself
  } else if (body !== undefined) {
    requestBody = JSON.stringify(body)
    requestHeaders.set('Content-Type', 'application/json')
  }

  let response: Response
  try {
    response = await fetch(API_BASE + path, {
      credentials: 'include',
      ...rest,
      headers: requestHeaders,
      body: requestBody,
    })
  } catch {
    throw new ApiError('NETWORK_ERROR', "Can't reach the server. Check your connection and try again.", 0)
  }

  if (response.status === 204) {
    return { data: undefined as T, message: '' }
  }

  let envelope: Envelope<T> | null = null
  try {
    envelope = (await response.json()) as Envelope<T>
  } catch {
    envelope = null
  }

  if (!envelope || typeof envelope !== 'object' || typeof envelope.success !== 'boolean') {
    // e.g. the backend is not running and the dev proxy answers with an empty 502/504
    throw new ApiError(
      'BAD_RESPONSE',
      `The server sent an unexpected response (HTTP ${response.status}).`,
      response.status,
    )
  }

  if (!envelope.success) {
    const { code, message, details } = envelope.error
    throw new ApiError(code, message, response.status, details)
  }

  return { data: envelope.data, message: envelope.message, meta: envelope.meta }
}

/** Shortcuts that return only `data`. */
export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'GET' }).then((r) => r.data),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'POST', body }).then((r) => r.data),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'PUT', body }).then((r) => r.data),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'PATCH', body }).then((r) => r.data),
  delete: <T = void>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'DELETE' }).then((r) => r.data),
}
