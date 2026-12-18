import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

type Props = {
  icon: LucideIcon
  /** Optional: a short line in bold. Small panels inside a section can leave it out. */
  title?: string
  children: ReactNode
  /** A button or link, e.g. "Find people". */
  action?: ReactNode
  className?: string
}

/**
 * The soft teal panel shown when a page or section has nothing in it yet (frontend/DESIGN.md:
 * "empty states" are one of the color blocks). The icon sits on a solid teal square.
 */
export function EmptyState({ icon: Icon, title, children, action, className }: Props) {
  return (
    <div
      className={cn(
        'flex flex-col items-center gap-3 rounded-lg bg-teal-soft px-6 text-center',
        title ? 'py-12' : 'py-9',
        className,
      )}
    >
      <span className="grid size-11 place-items-center rounded-lg bg-teal text-white" aria-hidden="true">
        <Icon className="size-6" />
      </span>
      {title && <p className="text-base font-semibold text-ink">{title}</p>}
      <div className="max-w-sm text-sm text-ink-muted">{children}</div>
      {action}
    </div>
  )
}
