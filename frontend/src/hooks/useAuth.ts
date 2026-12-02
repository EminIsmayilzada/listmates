import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

import { api, isApiError } from '@/lib/api'
import type { CurrentUser } from '@/lib/types'

export const AUTH_QUERY_KEY = ['auth', 'me'] as const

/** Opening this URL starts Google sign-in (a full page load, not a fetch). */
export const GOOGLE_LOGIN_URL = '/api/v1/auth/google/login'

async function fetchCurrentUser(): Promise<CurrentUser | null> {
  try {
    return await api.get<CurrentUser>('/auth/me')
  } catch (error) {
    if (isApiError(error) && error.status === 401) return null // not signed in, or the cookie expired
    throw error
  }
}

/** The signed-in user, or null when nobody is signed in. */
export function useAuth() {
  const query = useQuery({
    queryKey: AUTH_QUERY_KEY,
    queryFn: fetchCurrentUser,
    staleTime: 5 * 60_000,
  })
  return { user: query.data ?? null, isLoading: query.isPending, error: query.error }
}

export function useLogout() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: () => api.post<null>('/auth/logout'),
    onSettled: () => {
      // Forget everything the previous user loaded, then go to the login page.
      queryClient.clear()
      queryClient.setQueryData(AUTH_QUERY_KEY, null)
      navigate('/login', { replace: true })
    },
  })
}
