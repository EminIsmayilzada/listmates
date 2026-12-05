import { CalendarOffIcon } from 'lucide-react'
import { useLocation } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { calendarConnectUrl } from '@/lib/calendar'

/**
 * Shown while Google refused the user's stored Calendar token (googleReconnectNeeded from
 * GET /auth/me), so Calendar sync has stopped (issue #14). Reconnect runs Connect Google Calendar
 * again, which clears the flag on the server; the page load after Google's screen fetches /auth/me
 * again, so the banner goes away by itself.
 */
export function GoogleReconnectBanner() {
  const { user } = useAuth()
  const { pathname } = useLocation() // come back to the page the user is on
  if (!user?.googleReconnectNeeded) return null

  return (
    <div role="status" className="border-b border-amber-200 bg-amber-50 text-amber-950">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm sm:px-6">
        <CalendarOffIcon className="size-4 shrink-0 text-amber-700" aria-hidden />
        <p className="min-w-0 flex-1">Google Calendar stopped syncing. Reconnect it to keep your tasks in your calendar.</p>
        {/* A real link: the browser goes to Google and comes back to this page. */}
        <Button asChild size="sm" variant="outline" className="border-amber-300 bg-white hover:bg-amber-100">
          <a href={calendarConnectUrl(pathname)}>Reconnect</a>
        </Button>
      </div>
    </div>
  )
}
