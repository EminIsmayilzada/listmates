import { useQuery } from '@tanstack/react-query'
import { ArrowLeftIcon, EyeIcon, UsersRoundIcon } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { TaskList } from '@/components/lists/TaskList'
import { VisibilityBadge } from '@/components/lists/VisibilityBadge'
import { VisibilitySelect } from '@/components/lists/VisibilitySelect'
import { NotesEditor } from '@/components/notes/NotesEditor'
import { CommentsSection } from '@/components/social/CommentsSection'
import { ReactionBar } from '@/components/social/ReactionBar'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/hooks/useAuth'
import { useGroup, useMyGroups } from '@/hooks/useGroups'
import { useListVisibility } from '@/hooks/useListItems'
import { useReactions } from '@/hooks/useSocial'
import { isApiError } from '@/lib/api'
import { fetchList, listKey, VISIBILITY_STRIPS } from '@/lib/lists'
import type { Visibility } from '@/lib/types'
import { cn } from '@/lib/utils'

/** One list: its tasks and notes. Lists of other people open read-only. */
export function ListPage() {
  const { listId = '' } = useParams()
  const { user } = useAuth()
  const list = useQuery({ queryKey: listKey(listId), queryFn: () => fetchList(listId) })
  // Other people's Personal lists (only an admin sees those) get no comments or reactions.
  const social = list.data !== undefined && !(list.data.visibility === 'personal' && list.data.ownerId !== user?.id)
  const reactions = useReactions(listId, social)
  // Group lists: every member may change the tasks, and tasks can be assigned to members.
  const myGroups = useMyGroups()
  const groupId = list.data?.visibility === 'group' ? list.data.groupId : null
  const inGroup = groupId !== null && (myGroups.data ?? []).some((group) => group.id === groupId)
  const group = useGroup(groupId, inGroup)

  if (list.isPending) return <ListPageSkeleton />

  if (list.isError) {
    // A bad id, a deleted list and someone's private list all look the same (the API answers 404).
    const missing = isApiError(list.error, 'LIST_NOT_FOUND') || isApiError(list.error, 'VALIDATION_ERROR')
    return (
      <section className="flex flex-col items-center gap-4 py-16 text-center">
        <h1 className="text-2xl font-bold tracking-tight">{missing ? 'List not found' : "Couldn't load this list"}</h1>
        <p className="max-w-md text-muted-foreground">
          {missing ? "This list doesn't exist, or you don't have access to it." : list.error.message}
        </p>
        <div className="flex gap-2">
          {!missing && (
            <Button variant="outline" onClick={() => list.refetch()}>
              Try again
            </Button>
          )}
          <Button asChild>
            <Link to="/lists">Go to My lists</Link>
          </Button>
        </div>
      </section>
    )
  }

  const data = list.data
  // The server checks this again on every save; here it only decides what to show.
  const canManage = user !== null && (user.id === data.ownerId || user.role === 'admin')
  const editable = canManage || inGroup

  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <div className="space-y-3">
        <Link
          to="/lists"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeftIcon className="size-4" />
          My lists
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="min-w-0 text-[26px] leading-tight font-bold tracking-[-0.03em] break-words sm:text-[30px]">{data.title}</h1>
          <VisibilityBadge visibility={data.visibility} className="mt-2" />
        </div>
        {data.description && <p className="text-muted-foreground">{data.description}</p>}
        {social && reactions.data && (
          <ReactionBar listId={data.id} itemId={null} reactions={reactions.data.list} variant="full" />
        )}
        {group.data && (
          <Link
            to={`/groups/${group.data.id}`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-teal-dark hover:underline"
          >
            <UsersRoundIcon className="size-4" />
            {group.data.name} · {group.data.memberCount} members
          </Link>
        )}
        {canManage && <VisibilityField listId={data.id} visibility={data.visibility} groupId={data.groupId} />}
        {!editable && (
          <p className="inline-flex items-center gap-1.5 rounded-md bg-muted px-2.5 py-1 text-sm text-muted-foreground">
            <EyeIcon className="size-4" />
            You're viewing someone else's list. Only its owner can change it.
          </p>
        )}
      </div>

      <section className="relative overflow-hidden rounded-lg border border-border bg-card p-4 pt-5 sm:p-6 sm:pt-7">
        <span className={cn('absolute inset-x-0 top-0 h-1', VISIBILITY_STRIPS[data.visibility])} aria-hidden="true" />
        <TaskList
          list={data}
          editable={editable}
          itemReactions={social ? reactions.data?.items : undefined}
          members={group.data?.members}
        />
      </section>

      <section className="rounded-lg border border-border bg-card p-4 sm:p-6">
        {!editable && data.notes.length === 0 ? (
          <div className="space-y-3">
            <h2 className="text-base font-semibold">Notes</h2>
            <p className="text-sm text-muted-foreground">No notes.</p>
          </div>
        ) : (
          <NotesEditor key={data.id} listId={data.id} initialNotes={data.notes} editable={editable} />
        )}
      </section>

      {social && user && (
        <section className="rounded-lg border border-border bg-card p-4 sm:p-6">
          <CommentsSection listId={data.id} ownerId={data.ownerId} items={data.items} viewerId={user.id} />
        </section>
      )}
    </article>
  )
}

/** The owner's "Who can see this list" selector. A 5th Public list shows the server's 409 message. */
function VisibilityField({ listId, visibility, groupId }: { listId: string; visibility: Visibility; groupId: string | null }) {
  const { setVisibility, error } = useListVisibility(listId)
  return (
    <div className="max-w-sm space-y-1.5 pt-1">
      <Label htmlFor="list-visibility">Who can see this list</Label>
      <VisibilitySelect
        id="list-visibility"
        value={visibility}
        groupId={groupId}
        onChange={setVisibility}
        error={error?.message}
      />
    </div>
  )
}

function ListPageSkeleton() {
  return (
    <div className="mx-auto max-w-3xl space-y-6" aria-label="Loading list">
      <Skeleton className="h-4 w-20" />
      <Skeleton className="h-9 w-2/3" />
      <div className="space-y-3 rounded-lg border border-border bg-card p-6">
        <Skeleton className="h-5 w-24" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </div>
      <Skeleton className="h-40 w-full rounded-lg" />
    </div>
  )
}
