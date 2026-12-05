import { CheckIcon, ClockIcon, UserPlusIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import type { FollowStatus } from '@/lib/types'

const STATES: Record<FollowStatus, { label: string; icon: typeof CheckIcon; variant: 'default' | 'outline' }> = {
  none: { label: 'Follow', icon: UserPlusIcon, variant: 'default' },
  pending: { label: 'Requested', icon: ClockIcon, variant: 'outline' },
  following: { label: 'Following', icon: CheckIcon, variant: 'outline' },
}

type Props = {
  status: FollowStatus
  size?: 'sm' | 'default'
}

/** Follow / Requested / Following, from the profile's followStatus. Following and unfollowing come with issue #7. */
export function FollowButton({ status, size = 'default' }: Props) {
  const { label, icon: Icon, variant } = STATES[status]
  return (
    <Button variant={variant} size={size} disabled title="Following people comes with issue #7">
      <Icon />
      {label}
    </Button>
  )
}
