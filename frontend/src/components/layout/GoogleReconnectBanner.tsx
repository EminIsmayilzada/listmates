import { CalendarOffIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { GOOGLE_LOGIN_URL, useAuth } from '@/hooks/useAuth'

/**
 * Shown while Google refused the user's stored token (googleReconnectNeeded from GET /auth/me), so
 * Calendar sync has stopped (issue #14). Signing in again clears the flag on the server, and the
 * page reload after Google's screen fetches /auth/me again, so the banner goes away by itself.
 */
export function GoogleReconnectBanner() {
  const { user } = useAuth()
  if (!user?.googleReconnectNeeded) return null

  return (
    <div role="status" className="border-b border-amber-200 bg-amber-50 text-amber-950">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm sm:px-6">
        <CalendarOffIcon className="size-4 shrink-0 text-amber-700" aria-hidden />
        <p className="min-w-0 flex-1">Google Calendar stopped syncing. Reconnect your Google account.</p>
        {/* A real link: the browser goes to Google and comes back signed in again. */}
        <Button asChild size="sm" variant="outline" className="border-amber-300 bg-white hover:bg-amber-100">
          <a href={GOOGLE_LOGIN_URL}>Reconnect</a>
        </Button>
      </div>
    </div>
  )
}
