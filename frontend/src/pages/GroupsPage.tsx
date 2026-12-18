import { CrownIcon, UsersRoundIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { NewGroupDialog } from '@/components/groups/NewGroupDialog'
import { EmptyState } from '@/components/layout/EmptyState'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/hooks/useAuth'
import { useMyGroups } from '@/hooks/useGroups'

/** /groups: the groups you lead or belong to (issue #12). */
export function GroupsPage() {
  const { user } = useAuth()
  const groups = useMyGroups()

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        title="Groups"
        description="Share lists with friends and split the tasks."
        action={user && <NewGroupDialog userId={user.id} triggerVariant="coral" />}
        width="max-w-3xl"
      />

      {groups.isPending && (
        <div className="grid gap-4 sm:grid-cols-2" aria-label="Loading your groups">
          <Skeleton className="h-24 rounded-lg" />
          <Skeleton className="h-24 rounded-lg" />
        </div>
      )}

      {groups.isError && (
        <div className="rounded-lg border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn’t load your groups: {groups.error.message}</p>
          <Button variant="outline" onClick={() => groups.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {groups.isSuccess && groups.data.length === 0 && (
        <EmptyState icon={UsersRoundIcon} title="You’re not in a group yet">
          Make one with people who follow you, then create group lists everyone can edit.
        </EmptyState>
      )}

      {groups.isSuccess && groups.data.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2">
          {groups.data.map((group) => (
            <li
              key={group.id}
              className="relative flex flex-col gap-2 overflow-hidden rounded-lg border border-border bg-card p-4 pt-5 transition-[box-shadow,border-color] hover:border-line-strong hover:shadow-[0_4px_16px_rgb(11_18_32/0.06)]"
            >
              <span className="absolute inset-x-0 top-0 h-1 bg-coral-bright" aria-hidden="true" />
              <Link
                to={`/groups/${group.id}`}
                className="font-semibold leading-snug break-words after:absolute after:inset-0 hover:underline"
              >
                {group.name}
              </Link>
              <p className="flex items-center gap-3 text-sm text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <UsersRoundIcon className="size-4" />
                  {group.memberCount} {group.memberCount === 1 ? 'member' : 'members'}
                </span>
                {group.isLeader && (
                  <span className="inline-flex items-center gap-1 text-teal-dark">
                    <CrownIcon className="size-4" />
                    You lead it
                  </span>
                )}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
