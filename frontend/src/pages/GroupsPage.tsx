import { CrownIcon, UsersRoundIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { NewGroupDialog } from '@/components/groups/NewGroupDialog'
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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Groups</h1>
          <p className="text-sm text-muted-foreground">Share lists with friends and split the tasks.</p>
        </div>
        {user && <NewGroupDialog userId={user.id} />}
      </div>

      {groups.isPending && (
        <div className="grid gap-4 sm:grid-cols-2" aria-label="Loading your groups">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      )}

      {groups.isError && (
        <div className="rounded-xl border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn’t load your groups: {groups.error.message}</p>
          <Button variant="outline" onClick={() => groups.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {groups.isSuccess && groups.data.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
          <UsersRoundIcon className="size-8 text-teal" />
          <p className="font-semibold">You’re not in a group yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Make one with people who follow you, then create group lists everyone can edit.
          </p>
        </div>
      )}

      {groups.isSuccess && groups.data.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2">
          {groups.data.map((group) => (
            <li
              key={group.id}
              className="relative flex flex-col gap-2 rounded-xl border border-border bg-card p-4 transition-shadow hover:shadow-sm"
            >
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
