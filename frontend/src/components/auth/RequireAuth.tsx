import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '@/hooks/useAuth'

import { FullPageMessage } from './FullPageMessage'

/** Shows the page only to signed-in users; everyone else goes to /login. */
export function RequireAuth() {
  const { user, isLoading, error } = useAuth()
  const location = useLocation()

  if (isLoading) return <FullPageMessage>Loading…</FullPageMessage>
  if (error) {
    return (
      <FullPageMessage>
        Can't reach the ListMates server. Is the backend running? ({error.message})
      </FullPageMessage>
    )
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <Outlet />
}
