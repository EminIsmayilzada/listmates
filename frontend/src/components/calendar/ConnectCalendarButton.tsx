import { CalendarPlusIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { calendarConnectUrl, UNVERIFIED_APP_HINT } from '@/lib/calendar'

type Props = {
  /** The page Google sends the browser back to, e.g. "/settings". */
  next: string
  label?: string
  size?: 'default' | 'sm'
}

/** A link to Connect Google Calendar, with the line that explains Google's warning page. */
export function ConnectCalendarButton({ next, label = 'Connect Google Calendar', size = 'default' }: Props) {
  return (
    <div className="space-y-2">
      {/* A real link: the browser goes to Google's screen and comes back to `next`. */}
      <Button asChild size={size}>
        <a href={calendarConnectUrl(next)}>
          <CalendarPlusIcon />
          {label}
        </a>
      </Button>
      <p className="text-xs text-muted-foreground">{UNVERIFIED_APP_HINT}</p>
    </div>
  )
}
