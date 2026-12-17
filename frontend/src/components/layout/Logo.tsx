import { CheckIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

/** The ListMates mark (a check on a teal square) and name. Used in the navbar and on the legal pages. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('flex shrink-0 items-center gap-2 text-lg font-bold tracking-tight', className)}>
      <span className="grid size-8 place-items-center rounded-md bg-teal text-white" aria-hidden="true">
        <CheckIcon className="size-5" strokeWidth={3} />
      </span>
      <span>
        ListMates<span className="text-coral-bright" aria-hidden="true">.</span>
      </span>
    </span>
  )
}
