import { GlobeIcon, LockIcon, UsersIcon, UsersRoundIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { VISIBILITY_LABELS } from '@/lib/lists'
import type { Visibility } from '@/lib/types'
import { cn } from '@/lib/utils'

const STYLES: Record<Visibility, { className: string; icon: typeof GlobeIcon }> = {
  personal: { className: 'bg-muted text-muted-foreground', icon: LockIcon },
  network: { className: 'bg-teal-soft text-teal-dark', icon: UsersRoundIcon },
  public: { className: 'bg-coral-soft text-coral-dark', icon: GlobeIcon },
  group: { className: 'bg-coral-light text-[#7A2E10]', icon: UsersIcon },
}

export function VisibilityBadge({ visibility, className }: { visibility: Visibility; className?: string }) {
  const { className: colors, icon: Icon } = STYLES[visibility]
  return (
    <Badge className={cn(colors, className)}>
      <Icon />
      {VISIBILITY_LABELS[visibility]}
    </Badge>
  )
}
