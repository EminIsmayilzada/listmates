import { CheckIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { VisibilityBadge } from '@/components/lists/VisibilityBadge'
import { timeAgo } from '@/lib/dates'
import { VISIBILITY_STRIPS } from '@/lib/lists'
import type { FeedList, TodoList } from '@/lib/types'
import { cn, riseDelay } from '@/lib/utils'

import { UserAvatar } from './UserAvatar'

const PREVIEW_TASKS = 3

type Props = {
  list: TodoList | FeedList
  /** In the feed: who owns the list and when it last changed, above the title. */
  showOwner?: boolean
  /** Its place on the page, for the staggered entrance. */
  index?: number
}

/** Someone's list on their profile or in the feed: title, a few tasks, and how many are done. */
export function PublicListCard({ list, showOwner = false, index = 0 }: Props) {
  const total = list.items.length
  const done = list.items.filter((item) => item.done).length
  const owner = 'owner' in list ? list.owner : null
  return (
    <li
      style={{ animationDelay: riseDelay(index) }}
      className="relative flex animate-rise flex-col gap-3 overflow-hidden rounded-lg border border-border bg-card p-4 pt-5 transition-[box-shadow,border-color] hover:border-line-strong hover:shadow-[0_4px_16px_rgb(11_18_32/0.06)]">
      <span className={cn('absolute inset-x-0 top-0 h-1', VISIBILITY_STRIPS[list.visibility])} aria-hidden="true" />
      {showOwner && (
        <div className="flex items-center gap-2 text-sm">
          {owner ? (
            // Above the card-wide title link, so the name opens the profile instead.
            <Link to={`/u/${owner.id}`} className="relative z-10 flex items-center gap-2 font-medium hover:underline">
              <UserAvatar name={owner.name} avatarUrl={owner.avatarUrl} className="size-7" fallbackClassName="text-xs" />
              {owner.name}
            </Link>
          ) : (
            <span className="text-muted-foreground">A deleted account</span>
          )}
          <span className="text-muted-foreground" title={new Date(list.updatedAt).toLocaleString()}>
            · updated {timeAgo(list.updatedAt)}
          </span>
        </div>
      )}
      <Link
        to={`/lists/${list.id}`}
        className="font-semibold leading-snug after:absolute after:inset-0 after:content-[''] hover:underline"
      >
        <span className="line-clamp-2">{list.title}</span>
      </Link>
      {list.description && <p className="line-clamp-2 text-sm text-muted-foreground">{list.description}</p>}

      {total > 0 && (
        <ul className="space-y-1 text-sm">
          {list.items.slice(0, PREVIEW_TASKS).map((item) => (
            <li key={item.id} className="flex items-center gap-2">
              <span
                className={cn(
                  'flex size-4 shrink-0 items-center justify-center rounded-[4px] border-[1.5px]',
                  item.done ? 'border-teal bg-teal text-white' : 'border-input',
                )}
                aria-hidden
              >
                {item.done && <CheckIcon className="size-3" strokeWidth={3} />}
              </span>
              <span className={cn('truncate', item.done && 'text-muted-foreground line-through')}>{item.text}</span>
            </li>
          ))}
          {total > PREVIEW_TASKS && (
            <li className="pl-6 text-xs text-muted-foreground">+{total - PREVIEW_TASKS} more</li>
          )}
        </ul>
      )}

      <div className="mt-auto flex items-center justify-between gap-2 pt-1">
        <VisibilityBadge visibility={list.visibility} />
        <span className="text-xs text-muted-foreground">
          {total === 0 ? 'No tasks yet' : `${done} of ${total} done`}
        </span>
      </div>
    </li>
  )
}
