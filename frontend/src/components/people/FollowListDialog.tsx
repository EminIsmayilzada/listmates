import { useQuery } from '@tanstack/react-query'

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { fetchFollowers, fetchFollowing, followersKey, followingKey } from '@/lib/users'

import { PersonRow } from './PersonRow'

export type FollowListKind = 'followers' | 'following'

type Props = {
  userId: string
  name: string
  isMe: boolean
  /** Which list is open; null when the dialog is closed. */
  kind: FollowListKind | null
  onClose: () => void
}

/** The people who follow someone, or whom they follow (accepted follows only). */
export function FollowListDialog({ userId, name, isMe, kind, onClose }: Props) {
  const people = useQuery({
    queryKey: kind === 'following' ? followingKey(userId) : followersKey(userId),
    queryFn: () => (kind === 'following' ? fetchFollowing(userId) : fetchFollowers(userId)),
    enabled: kind !== null,
  })

  const title = kind === 'following' ? 'Following' : 'Followers'
  const empty =
    kind === 'following'
      ? `${isMe ? 'You don’t' : `${name} doesn’t`} follow anyone yet.`
      : `No one follows ${isMe ? 'you' : name} yet.`

  return (
    <Dialog open={kind !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{isMe ? 'Your' : `${name}’s`} {title.toLowerCase()}</DialogDescription>
        </DialogHeader>
        <div className="-mx-3 max-h-80 overflow-y-auto">
          {people.isPending && (
            <div className="space-y-2 px-3">
              {[0, 1].map((n) => (
                <Skeleton key={n} className="h-10" />
              ))}
            </div>
          )}
          {people.isError && <p className="px-3 text-sm text-destructive">{people.error.message}</p>}
          {people.data?.length === 0 && <p className="px-3 py-4 text-sm text-muted-foreground">{empty}</p>}
          {people.data && people.data.length > 0 && (
            <ul>
              {people.data.map((person) => (
                <li key={person.id}>
                  <PersonRow person={person} onOpen={onClose} />
                </li>
              ))}
            </ul>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
