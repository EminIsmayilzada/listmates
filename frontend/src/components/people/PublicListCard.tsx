import { CheckIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { VisibilityBadge } from '@/components/lists/VisibilityBadge'
import type { TodoList } from '@/lib/types'
import { cn } from '@/lib/utils'

const PREVIEW_TASKS = 3

/** Someone's list on their profile (or in the feed): title, a few tasks, and how many are done. */
export function PublicListCard({ list }: { list: TodoList }) {
  const total = list.items.length
  const done = list.items.filter((item) => item.done).length
  return (
    <li className="relative flex flex-col gap-3 rounded-xl border border-border bg-card p-4 transition-shadow hover:shadow-sm">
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
                  'flex size-4 shrink-0 items-center justify-center rounded border',
                  item.done ? 'border-teal bg-teal text-white' : 'border-input',
                )}
                aria-hidden
              >
                {item.done && <CheckIcon className="size-3" />}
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
