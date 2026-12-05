import { ArrowLeftIcon, ListTodoIcon } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { ScheduleMeetingDialog } from '@/components/groups/ScheduleMeetingDialog'
import { NewListDialog } from '@/components/lists/NewListDialog'
import { PublicListCard } from '@/components/people/PublicListCard'
import { UserAvatar } from '@/components/people/UserAvatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/hooks/useAuth'
import { useGroup } from '@/hooks/useGroups'
import { isApiError } from '@/lib/api'

/** /groups/:groupId: a group's members and its group lists. Only members can open it. */
export function GroupPage() {
  const { groupId = '' } = useParams()
  const { user } = useAuth()
  const group = useGroup(groupId)

  if (group.isPending) {
    return (
      <div className="mx-auto max-w-3xl space-y-6" aria-label="Loading the group">
        <Skeleton className="h-4 w-20" />
        <Skeleton className="h-9 w-1/2" />
        <Skeleton className="h-32 w-full rounded-xl" />
      </div>
    )
  }

  if (group.isError) {
    // Not a member, a deleted group and a bad id all look the same (404).
    const missing = isApiError(group.error, 'GROUP_NOT_FOUND') || isApiError(group.error, 'VALIDATION_ERROR')
    return (
      <section className="flex flex-col items-center gap-4 py-16 text-center">
        <h1 className="text-2xl font-bold tracking-tight">{missing ? 'Group not found' : "Couldn't load this group"}</h1>
        <p className="max-w-md text-muted-foreground">
          {missing ? "This group doesn't exist, or you're not in it." : group.error.message}
        </p>
        <Button asChild>
          <Link to="/groups">Go to Groups</Link>
        </Button>
      </section>
    )
  }

  const data = group.data
  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <div className="space-y-3">
        <Link to="/groups" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeftIcon className="size-4" />
          Groups
        </Link>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight break-words sm:text-3xl">{data.name}</h1>
            <p className="text-sm text-muted-foreground">
              {data.memberCount} {data.memberCount === 1 ? 'member' : 'members'} · everyone can edit the group’s lists
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <ScheduleMeetingDialog group={{ id: data.id, name: data.name }} />
            <NewListDialog group={{ id: data.id, name: data.name }} />
          </div>
        </div>
      </div>

      <section className="rounded-xl border border-border bg-card p-4 sm:p-6">
        <h2 className="mb-3 text-lg font-semibold">Members</h2>
        <ul className="grid gap-2 sm:grid-cols-2">
          {data.members.map((member) => (
            <li key={member.id}>
              <Link to={`/u/${member.id}`} className="flex items-center gap-3 rounded-lg p-2 hover:bg-muted/60">
                <UserAvatar name={member.name} avatarUrl={member.avatarUrl} />
                <span className="min-w-0 flex-1 truncate font-medium">
                  {member.name}
                  {member.id === user?.id && <span className="font-normal text-muted-foreground"> (you)</span>}
                </span>
                {member.isLeader && <Badge variant="secondary">Leader</Badge>}
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Group lists</h2>
        {data.lists.length === 0 ? (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border bg-card px-6 py-10 text-center">
            <ListTodoIcon className="size-7 text-teal" />
            <p className="text-sm text-muted-foreground">
              No group lists yet. Create one and assign its tasks to members.
            </p>
          </div>
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2">
            {data.lists.map((list) => (
              <PublicListCard key={list.id} list={list} />
            ))}
          </ul>
        )}
      </section>
    </article>
  )
}
