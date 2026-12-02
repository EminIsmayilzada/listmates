import { GlobeIcon, LockIcon, UsersIcon, UsersRoundIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { VISIBILITY_LABELS } from '@/lib/lists'
import type { Visibility } from '@/lib/types'
import { cn } from '@/lib/utils'

const STYLES: Record<Visibility, { className: string; icon: typeof GlobeIcon }> = {
  personal: { className: 'bg-muted text-muted-foreground', icon: LockIcon },
  network: { className: 'bg-[#E3EAF4] text-[#34598A]', icon: UsersRoundIcon },
  public: { className: 'bg-teal-soft text-teal-dark', icon: GlobeIcon },
  group: { className: 'bg-[#ECE8F8] text-[#5B3FB8]', icon: UsersIcon },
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
