import { Link } from 'react-router-dom'

import { Badge } from '@/components/ui/badge'
import type { FollowStatus } from '@/lib/types'

import { UserAvatar } from './UserAvatar'

const STATUS_LABELS: Partial<Record<FollowStatus, string>> = { pending: 'Requested', following: 'Following' }

type Props = {
  person: { id: string; name: string; avatarUrl: string | null; followStatus?: FollowStatus }
  onOpen?: () => void
}

/** A person in a list of people (search results), linking to their profile. */
export function PersonRow({ person, onOpen }: Props) {
  const status = person.followStatus && STATUS_LABELS[person.followStatus]
  return (
    <Link
      to={`/u/${person.id}`}
      onClick={onOpen}
      className="flex items-center gap-3 rounded-lg px-3 py-2 outline-none hover:bg-muted focus-visible:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
    >
      <UserAvatar name={person.name} avatarUrl={person.avatarUrl} className="size-8" />
      <span className="min-w-0 flex-1 truncate font-medium">{person.name}</span>
      {status && <Badge className="bg-teal-soft text-teal-dark">{status}</Badge>}
    </Link>
  )
}
