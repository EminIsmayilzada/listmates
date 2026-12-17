import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

type Props = {
  title: string
  description?: ReactNode
  /** Buttons on the right. On the teal band use variant="coral" or "outline"; the teal default button would not show. */
  action?: ReactNode
  /** The page's own max width (e.g. "max-w-2xl"), so the title lines up with the content below. */
  width?: string
}

/**
 * The solid teal band with the page title, used on the main pages (My lists, My tasks, Groups, Feed).
 * It must be the first thing on the page: it reaches up to the navbar and out to both edges of the
 * window, while its content keeps the same width and padding as the page (see AppLayout's <main>).
 * Text on the band is white (3.3:1 on #0E9E93, so it stays large or medium-weight).
 */
export function PageHeader({ title, description, action, width }: Props) {
  return (
    <header className="relative -mt-6 mx-[calc(50%-50vw)] w-screen overflow-hidden bg-teal text-white sm:-mt-8">
      {/* A faint ring in the corner, only for looks */}
      <span
        className="pointer-events-none absolute -top-16 -right-20 size-40 rounded-full border-[20px] border-white/20 sm:-right-10 sm:size-56 sm:border-[28px]"
        aria-hidden="true"
      />
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6">
        <div
          className={cn(
            'mx-auto flex flex-wrap items-end justify-between gap-x-4 gap-y-3 py-7 sm:py-9',
            width,
          )}
        >
          <div className="min-w-0">
            <h1 className="text-[28px] leading-tight font-bold tracking-[-0.03em] sm:text-[34px]">{title}</h1>
            {description && <div className="mt-1.5 text-sm font-semibold text-white">{description}</div>}
          </div>
          {/* text-foreground: white buttons and selects (outline variant) don't set their own text color */}
          {action && <div className="flex shrink-0 items-center gap-2 text-foreground">{action}</div>}
        </div>
      </div>
    </header>
  )
}

/** A small coral tag inside a PageHeader description, e.g. "4 of 4 Public". */
export function HeaderTag({ children }: { children: ReactNode }) {
  return <span className="rounded-[3px] bg-coral px-1.5 py-px font-semibold text-white">{children}</span>
}
