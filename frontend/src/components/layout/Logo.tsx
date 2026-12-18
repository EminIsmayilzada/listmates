import { CheckIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

/**
 * The ListMates mark (a check on a teal square) and name. Used in the navbar, on the legal pages and,
 * with onTeal, on the sign-in page's teal half (the square turns white so it still shows).
 */
export function Logo({ className, onTeal = false }: { className?: string; onTeal?: boolean }) {
  return (
    <span className={cn('flex shrink-0 items-center gap-2 text-lg font-bold tracking-tight', className)}>
      <span
        className={cn('grid size-8 place-items-center rounded-md', onTeal ? 'bg-white text-teal' : 'bg-teal text-white')}
        aria-hidden="true"
      >
        <CheckIcon className="size-5" strokeWidth={3} />
      </span>
      <span>
        ListMates<span className="text-coral-bright" aria-hidden="true">.</span>
      </span>
    </span>
  )
}
