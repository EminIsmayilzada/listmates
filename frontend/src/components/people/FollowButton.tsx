import { CheckIcon, ClockIcon, UserPlusIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useFollowAction } from '@/hooks/useFollow'
import type { FollowStatus } from '@/lib/types'

type Props = {
  userId: string
  name: string
  status: FollowStatus
  size?: 'sm' | 'default'
}

/**
 * Follow -> Requested (they must accept) -> Following.
 * Clicking Requested cancels the request; clicking Following asks before unfollowing,
 * because following again needs a new request.
 */
export function FollowButton({ userId, name, status, size = 'default' }: Props) {
  const follow = useFollowAction(userId, name)
  const [confirming, setConfirming] = useState(false)
  const busy = follow.isPending

  if (status === 'none') {
    return (
      <Button size={size} disabled={busy} onClick={() => follow.mutate('follow')}>
        <UserPlusIcon />
        Follow
      </Button>
    )
  }

  if (status === 'pending') {
    return (
      <Button
        variant="outline"
        size={size}
        disabled={busy}
        onClick={() => follow.mutate('unfollow')}
        title="Click to cancel your request"
        aria-label={`Follow request sent to ${name}. Click to cancel it.`}
      >
        <ClockIcon />
        Requested
      </Button>
    )
  }

  return (
    <>
      <Button variant="outline" size={size} disabled={busy} onClick={() => setConfirming(true)}>
        <CheckIcon />
        Following
      </Button>
      <Dialog open={confirming} onOpenChange={setConfirming}>
        <DialogContent className="sm:max-w-sm">
          <DialogHeader>
            <DialogTitle>Unfollow {name}?</DialogTitle>
            <DialogDescription>
              You’ll stop seeing their Network lists and their updates in your feed. To follow again you’ll
              need to send a new request.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button
              variant="destructive"
              disabled={busy}
              onClick={() => follow.mutate('unfollow', { onSuccess: () => setConfirming(false) })}
            >
              Unfollow
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
