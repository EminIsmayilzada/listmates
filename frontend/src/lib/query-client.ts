import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api'

const AUTH_QUERY_KEY = ['auth', 'me']

// When any request says "not signed in" (e.g. the 7-day cookie expired), mark the user as signed out.
// RequireAuth then sends them to the login page.
function handleSignedOut(error: unknown) {
  if (error instanceof ApiError && error.status === 401) {
    queryClient.setQueryData(AUTH_QUERY_KEY, null)
  }
}

export const queryClient: QueryClient = new QueryClient({
  queryCache: new QueryCache({ onError: handleSignedOut }),
  mutationCache: new MutationCache({ onError: handleSignedOut }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Retrying a 4xx (not signed in, not found, validation) never helps; retry network/5xx twice.
      retry: (failureCount, error) => {
        if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false
        return failureCount < 2
      },
    },
  },
})
