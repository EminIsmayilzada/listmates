import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarCheckIcon, CalendarOffIcon } from 'lucide-react'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { AUTH_QUERY_KEY } from '@/hooks/useAuth'
import { disconnectCalendar } from '@/lib/calendar'
import { errorMessage } from '@/lib/errors'
import type { CurrentUser } from '@/lib/types'

import { ConnectCalendarButton } from './ConnectCalendarButton'

/** The "Google Calendar" section of /settings: connect, reconnect or disconnect (issues #14, #15). */
export function CalendarSettings({ user }: { user: CurrentUser }) {
  const queryClient = useQueryClient()

  const disconnect = useMutation({
    mutationFn: disconnectCalendar,
    onSuccess: (saved) => {
      queryClient.setQueryData(AUTH_QUERY_KEY, saved)
      toast.success('Google Calendar disconnected. Events already in your calendar stay there.')
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const connected = user.calendarConnected
  const status = connected ? 'Connected' : user.googleReconnectNeeded ? 'Needs reconnecting' : 'Not connected'

  return (
    <Card>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold">Google Calendar</h2>
          <Badge
            variant={connected ? 'default' : 'outline'}
            className={connected ? 'bg-teal text-white' : user.googleReconnectNeeded ? 'border-amber-300 text-amber-800' : ''}
          >
            {connected ? <CalendarCheckIcon aria-hidden /> : <CalendarOffIcon aria-hidden />}
            {status}
          </Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Tasks with a due date in your lists show up in your Google Calendar, and you can schedule group meetings
          with Google Meet.
        </p>

        {connected ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant="outline"
              disabled={disconnect.isPending}
              onClick={() => disconnect.mutate()}
            >
              {disconnect.isPending ? 'Disconnecting…' : 'Disconnect'}
            </Button>
            <p className="text-xs text-muted-foreground">Events already in your calendar stay there.</p>
          </div>
        ) : (
          <ConnectCalendarButton
            next="/settings"
            label={user.googleReconnectNeeded ? 'Reconnect Google Calendar' : 'Connect Google Calendar'}
          />
        )}
      </CardContent>
    </Card>
  )
}
