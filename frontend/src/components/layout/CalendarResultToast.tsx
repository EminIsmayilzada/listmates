import { useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'

import { useAuth } from '@/hooks/useAuth'
import { CALENDAR_PARAM, isCalendarOutcome } from '@/lib/calendar'

const TOAST_ID = 'calendar-result' // the same toast once, even if the effect runs twice

/**
 * After Connect Google Calendar, Google sends the browser back to the page it started from with
 * ?calendar=connected, denied, wrong_account or failed. This shows what happened and removes the
 * parameter, so a reload doesn't show it again. Mounted in AppLayout, so it works on every page.
 */
export function CalendarResultToast() {
  const [params, setParams] = useSearchParams()
  const { user } = useAuth()
  const outcome = params.get(CALENDAR_PARAM)

  useEffect(() => {
    if (!isCalendarOutcome(outcome)) return
    switch (outcome) {
      case 'connected':
        toast.success('Google Calendar connected. Your tasks with a due date are being added to it.', { id: TOAST_ID })
        break
      case 'denied':
        toast.warning("Google Calendar isn't connected: the Calendar permission wasn't ticked.", { id: TOAST_ID })
        break
      case 'wrong_account':
        toast.error(
          `That's a different Google account. Connect Calendar with the account you sign in with${user ? ` (${user.email})` : ''}.`,
          { id: TOAST_ID },
        )
        break
      case 'failed':
        toast.error("Couldn't connect Google Calendar. Please try again.", { id: TOAST_ID })
        break
    }
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.delete(CALENDAR_PARAM)
        return next
      },
      { replace: true },
    )
  }, [outcome, user, setParams])

  return null
}
