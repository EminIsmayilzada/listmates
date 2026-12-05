import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CopyIcon, ExternalLinkIcon, VideoIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useLocation } from 'react-router-dom'
import { toast } from 'sonner'

import { ConnectCalendarButton } from '@/components/calendar/ConnectCalendarButton'
import { FieldError } from '@/components/lists/FieldError'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { AUTH_QUERY_KEY, useAuth } from '@/hooks/useAuth'
import { isApiError } from '@/lib/api'
import { calendarConnectUrl } from '@/lib/calendar'
import { addDays, describeDay, today } from '@/lib/dates'
import { fieldError } from '@/lib/errors'
import { MEETING_DURATIONS, MEETING_TITLE_MAX, scheduleMeeting } from '@/lib/groups'
import type { Meeting } from '@/lib/types'

type Props = { group: { id: string; name: string } }

const DEFAULT_TIME = '15:00'
const DEFAULT_DURATION = '30'

/** "30 minutes", "1 hour", "1 h 30 min", "2 hours" */
function durationLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${minutes} minutes`
  if (rest === 0) return hours === 1 ? '1 hour' : `${hours} hours`
  return `${hours} h ${rest} min`
}

/** "tomorrow, 15:00–15:30" from the API's Baku times ("2026-12-20T15:00:00+04:00"). */
function meetingTime(meeting: Meeting): string {
  return `${describeDay(meeting.start.slice(0, 10))}, ${meeting.start.slice(11, 16)}–${meeting.end.slice(11, 16)}`
}

/**
 * "Schedule meeting" on a group's page (issue #15): the meeting goes into your own Google Calendar
 * with a Meet link, and Google emails every member an invitation. Without Google Calendar connected
 * it explains that and links to Connect Google Calendar instead of showing the form.
 */
export function ScheduleMeetingDialog({ group }: Props) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [day, setDay] = useState(() => addDays(today(), 1))
  const [time, setTime] = useState(DEFAULT_TIME)
  const [duration, setDuration] = useState(DEFAULT_DURATION)
  const queryClient = useQueryClient()
  const { user } = useAuth()
  const { pathname } = useLocation() // Google brings the browser back to this group's page

  const schedule = useMutation({
    mutationFn: () => scheduleMeeting(group.id, { title, start: `${day}T${time}`, durationMinutes: Number(duration) }),
    onSuccess: () => toast.success('Meeting scheduled. Google sent the invitations.'),
    onError: (error) => {
      // The server may have just marked the account (reconnect banner), or Calendar was disconnected
      // in another tab: reload the account so the dialog shows the connect step.
      if (isApiError(error, 'GOOGLE_RECONNECT_NEEDED') || isApiError(error, 'CALENDAR_NOT_CONNECTED')) {
        void queryClient.invalidateQueries({ queryKey: AUTH_QUERY_KEY })
      }
    },
  })

  function handleOpenChange(next: boolean) {
    setOpen(next)
    if (next) {
      setTitle('')
      setDay(addDays(today(), 1))
      setTime(DEFAULT_TIME)
      setDuration(DEFAULT_DURATION)
      schedule.reset()
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    schedule.mutate()
  }

  async function copyLink(link: string) {
    try {
      await navigator.clipboard.writeText(link)
      toast.success('Meet link copied.')
    } catch {
      toast.error("Couldn't copy the link. Select it and copy it yourself.")
    }
  }

  const reconnect = isApiError(schedule.error, 'GOOGLE_RECONNECT_NEEDED')
  const notConnected = user?.calendarConnected === false || isApiError(schedule.error, 'CALENDAR_NOT_CONNECTED')
  const startError = fieldError(schedule.error, 'start')
  const otherError =
    schedule.error && !reconnect && !isApiError(schedule.error, 'VALIDATION_ERROR') ? schedule.error.message : undefined
  const meeting = schedule.data

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <VideoIcon />
          Schedule meeting
        </Button>
      </DialogTrigger>
      <DialogContent>
        {notConnected && !meeting ? (
          <div className="space-y-4">
            <DialogHeader>
              <DialogTitle>Connect Google Calendar first</DialogTitle>
              <DialogDescription>
                Meetings go into your own Google Calendar with a Google Meet link, and Google emails every member of{' '}
                {group.name} an invitation. Connect Google Calendar to schedule one.
              </DialogDescription>
            </DialogHeader>
            <ConnectCalendarButton
              next={pathname}
              label={user?.googleReconnectNeeded ? 'Reconnect Google Calendar' : 'Connect Google Calendar'}
            />
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
            </DialogFooter>
          </div>
        ) : meeting ? (
          <div className="space-y-4">
            <DialogHeader>
              <DialogTitle>Meeting scheduled</DialogTitle>
              <DialogDescription>
                {meetingTime(meeting)} (Baku time). It's in your Google Calendar, and every member of {group.name} got
                an email invitation.
              </DialogDescription>
            </DialogHeader>

            {meeting.meetLink ? (
              <div className="space-y-2">
                <Label htmlFor="meet-link">Google Meet link</Label>
                <Input id="meet-link" value={meeting.meetLink} readOnly onFocus={(event) => event.target.select()} />
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                Google is still creating the Meet link. You'll find it in the calendar event in a moment.
              </p>
            )}

            <DialogFooter>
              {meeting.meetLink ? (
                <>
                  <Button type="button" variant="outline" onClick={() => copyLink(meeting.meetLink ?? '')}>
                    <CopyIcon />
                    Copy link
                  </Button>
                  <Button asChild>
                    <a href={meeting.meetLink} target="_blank" rel="noopener noreferrer">
                      <ExternalLinkIcon />
                      Open Meet
                    </a>
                  </Button>
                </>
              ) : (
                meeting.htmlLink && (
                  <Button asChild>
                    <a href={meeting.htmlLink} target="_blank" rel="noopener noreferrer">
                      <ExternalLinkIcon />
                      Open in Google Calendar
                    </a>
                  </Button>
                )
              )}
            </DialogFooter>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <DialogHeader>
              <DialogTitle>Schedule a meeting</DialogTitle>
              <DialogDescription>
                A Google Meet meeting in your Google Calendar. Every member of {group.name} gets an email invitation.
              </DialogDescription>
            </DialogHeader>

            <div className="space-y-2">
              <Label htmlFor="meeting-title">Title</Label>
              <Input
                id="meeting-title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="e.g. Sprint planning"
                maxLength={MEETING_TITLE_MAX}
                autoFocus
                aria-invalid={Boolean(fieldError(schedule.error, 'title'))}
              />
              <FieldError message={fieldError(schedule.error, 'title')} />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="meeting-day">Date</Label>
                <Input
                  id="meeting-day"
                  type="date"
                  value={day}
                  min={today()}
                  required
                  onChange={(event) => setDay(event.target.value)}
                  aria-invalid={Boolean(startError)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="meeting-time">
                  Time <span className="font-normal text-muted-foreground">(Baku)</span>
                </Label>
                <Input
                  id="meeting-time"
                  type="time"
                  value={time}
                  step={300}
                  required
                  onChange={(event) => setTime(event.target.value)}
                  aria-invalid={Boolean(startError)}
                />
              </div>
            </div>
            <FieldError message={startError} />

            <div className="space-y-2">
              <Label htmlFor="meeting-duration">Duration</Label>
              <Select value={duration} onValueChange={setDuration}>
                <SelectTrigger id="meeting-duration" className="w-full">
                  <SelectValue>{durationLabel(Number(duration))}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {MEETING_DURATIONS.map((minutes) => (
                    <SelectItem key={minutes} value={String(minutes)}>
                      {durationLabel(minutes)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <FieldError message={fieldError(schedule.error, 'durationMinutes')} />
            </div>

            {reconnect && (
              <div role="alert" className="space-y-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-950">
                <p>{schedule.error?.message}</p>
                <Button asChild size="sm" variant="outline" className="border-amber-300 bg-white hover:bg-amber-100">
                  <a href={calendarConnectUrl(pathname)}>Reconnect Google Calendar</a>
                </Button>
              </div>
            )}
            {otherError && <FieldError message={otherError} />}

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={schedule.isPending}>
                {schedule.isPending ? 'Scheduling…' : 'Schedule'}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
