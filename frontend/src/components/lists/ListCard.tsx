import { useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { GripVerticalIcon, MoreHorizontalIcon, PencilIcon, Trash2Icon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { VISIBILITY_STRIPS } from '@/lib/lists'
import type { TodoList } from '@/lib/types'
import { cn, riseDelay } from '@/lib/utils'

import { VisibilityBadge } from './VisibilityBadge'

type Props = {
  list: TodoList
  onRename: (list: TodoList) => void
  onDelete: (list: TodoList) => void
  /** Its place on the page, for the staggered entrance. */
  index?: number
}

function taskSummary(list: TodoList): string {
  const total = list.items.length
  if (total === 0) return 'No tasks yet'
  const done = list.items.filter((item) => item.done).length
  return `${total} ${total === 1 ? 'task' : 'tasks'} · ${done} done`
}

/** One list on My lists. Drag it by the handle (mouse, touch, or keyboard: Space then arrows). */
export function ListCard({ list, onRename, onDelete, index = 0 }: Props) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: list.id })

  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition, animationDelay: riseDelay(index) }}
      className={cn(
        'group relative flex animate-rise flex-col gap-3 overflow-hidden rounded-lg border border-border bg-card p-4 pt-5 transition-[box-shadow,border-color] hover:border-line-strong hover:shadow-[0_4px_16px_rgb(11_18_32/0.06)]',
        isDragging && 'z-10 shadow-lg ring-2 ring-teal-bright/50',
      )}
    >
      <span className={cn('absolute inset-x-0 top-0 h-1', VISIBILITY_STRIPS[list.visibility])} aria-hidden="true" />
      <div className="flex items-start gap-1">
        <button
          ref={setActivatorNodeRef}
          type="button"
          className="relative z-10 -ml-1.5 cursor-grab touch-none rounded p-1 text-muted-foreground hover:bg-muted active:cursor-grabbing"
          aria-label={`Reorder ${list.title}`}
          {...attributes}
          {...listeners}
        >
          <GripVerticalIcon className="size-4" />
        </button>

        <Link
          to={`/lists/${list.id}`}
          className="min-w-0 flex-1 font-semibold leading-snug after:absolute after:inset-0 after:content-[''] hover:underline"
        >
          <span className="line-clamp-2">{list.title}</span>
        </Link>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" className="relative z-10 -mr-1.5" aria-label={`More for ${list.title}`}>
              <MoreHorizontalIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => onRename(list)}>
              <PencilIcon />
              Rename
            </DropdownMenuItem>
            <DropdownMenuItem variant="destructive" onSelect={() => onDelete(list)}>
              <Trash2Icon />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {list.description && <p className="line-clamp-2 text-sm text-muted-foreground">{list.description}</p>}

      <div className="mt-auto flex items-center justify-between gap-2 pt-1">
        <VisibilityBadge visibility={list.visibility} />
        <span className="text-xs text-muted-foreground">{taskSummary(list)}</span>
      </div>
    </li>
  )
}
