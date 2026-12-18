import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BellIcon, CheckCheckIcon, CheckIcon } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Skeleton } from '@/components/ui/skeleton'
import { timeAgo } from '@/lib/dates'
import {
  appLink,
  fetchRecentNotifications,
  fetchUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
  NOTIFICATIONS_KEY,
  UNREAD_KEY,
  UNREAD_POLL_MS,
} from '@/lib/notifications'
import type { AppNotification } from '@/lib/types'
import { cn } from '@/lib/utils'

/**
 * The bell in the top bar (issue #11): the unread count, asked for every 30 seconds, and the
 * latest notifications when opened. Opening one marks it read and goes to its link.
 */
export function NotificationsBell() {
  const [open, setOpen] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const unread = useQuery({ queryKey: UNREAD_KEY, queryFn: fetchUnreadCount, refetchInterval: UNREAD_POLL_MS })
  const recent = useQuery({ queryKey: NOTIFICATIONS_KEY, queryFn: fetchRecentNotifications, enabled: open })

  function setRead(ids: 'all' | string) {
    queryClient.setQueryData<AppNotification[]>(NOTIFICATIONS_KEY, (list) =>
      list?.map((n) => (ids === 'all' || n.id === ids ? { ...n, read: true } : n)),
    )
  }

  const readOne = useMutation({
    mutationFn: markNotificationRead,
    onMutate: (id) => {
      const wasUnread = recent.data?.some((n) => n.id === id && !n.read)
      setRead(id)
      if (wasUnread) queryClient.setQueryData<number>(UNREAD_KEY, (count) => Math.max(0, (count ?? 1) - 1))
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  })

  const readAll = useMutation({
    mutationFn: markAllNotificationsRead,
    onMutate: () => {
      setRead('all')
      queryClient.setQueryData<number>(UNREAD_KEY, 0)
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  })

  function openNotification(notification: AppNotification) {
    if (!notification.read) readOne.mutate(notification.id)
    const target = appLink(notification.link)
    if (!target) return
    setOpen(false)
    if (target.external) window.open(target.href, '_blank', 'noopener,noreferrer')
    else navigate(target.href)
  }

  const count = unread.data ?? 0
  const label = count > 0 ? `Notifications, ${count} unread` : 'Notifications'

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (next) void queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_KEY })
      }}
    >
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={label} title={label} className="relative">
          <BellIcon />
          {count > 0 && (
            <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-[4px] bg-coral px-1 text-[10px] leading-none font-bold text-white ring-2 ring-card">
              {count > 99 ? '99+' : count}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[22rem] max-w-[calc(100vw-1rem)] p-0">
        <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-2">
          <h2 className="text-sm font-semibold">Notifications</h2>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 text-xs text-teal-dark"
            disabled={count === 0 || readAll.isPending}
            onClick={() => readAll.mutate()}
          >
            <CheckCheckIcon />
            Mark all read
          </Button>
        </div>

        <div className="max-h-[26rem] overflow-y-auto">
          {recent.isPending && (
            <div className="space-y-2 p-3" aria-label="Loading notifications">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          )}
          {recent.isError && (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              Couldn’t load notifications: {recent.error.message}
            </p>
          )}
          {recent.isSuccess && recent.data.length === 0 && (
            <p className="px-3 py-8 text-center text-sm text-muted-foreground">No notifications yet.</p>
          )}
          {recent.isSuccess && recent.data.length > 0 && (
            <ul className="divide-y divide-border">
              {recent.data.map((notification) => (
                <NotificationRow
                  key={notification.id}
                  notification={notification}
                  onOpen={() => openNotification(notification)}
                  onMarkRead={() => readOne.mutate(notification.id)}
                />
              ))}
            </ul>
          )}
        </div>
      </PopoverContent>
    </Popover>
  )
}

type RowProps = { notification: AppNotification; onOpen: () => void; onMarkRead: () => void }

function NotificationRow({ notification, onOpen, onMarkRead }: RowProps) {
  const { actor, read, text, createdAt } = notification
  return (
    <li className={cn('group relative flex items-start gap-3 px-3 py-2.5 hover:bg-muted/60', !read && 'bg-teal-soft/40')}>
      {actor ? (
        <UserAvatar name={actor.name} avatarUrl={actor.avatarUrl} className="size-8" />
      ) : (
        <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground">
          <BellIcon className="size-4" />
        </span>
      )}
      <button type="button" onClick={onOpen} className="min-w-0 flex-1 text-left after:absolute after:inset-0">
        <span className={cn('block text-sm break-words', !read && 'font-medium')}>{text}</span>
        <time dateTime={createdAt} className="text-xs text-muted-foreground">
          {timeAgo(createdAt)}
        </time>
      </button>
      {!read && (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onMarkRead}
          aria-label="Mark as read"
          title="Mark as read"
          className="relative z-10 size-7 shrink-0 text-teal"
        >
          <span className="size-2 rounded-full bg-teal group-hover:hidden" aria-hidden />
          <CheckIcon className="hidden group-hover:block" />
        </Button>
      )}
    </li>
  )
}
