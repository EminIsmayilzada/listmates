import { Link } from 'react-router-dom'

import { cn } from '@/lib/utils'

/** "Privacy policy · Terms of service": in the login page and app footers, and on the legal pages. */
export function LegalLinks({ className }: { className?: string }) {
  return (
    <nav aria-label="Legal" className={cn('flex items-center justify-center gap-2 text-xs text-muted-foreground', className)}>
      <Link to="/privacy" className="hover:text-foreground hover:underline">
        Privacy policy
      </Link>
      <span aria-hidden="true">·</span>
      <Link to="/terms" className="hover:text-foreground hover:underline">
        Terms of service
      </Link>
    </nav>
  )
}
