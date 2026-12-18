import { CheckIcon, UserCheckIcon, XIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { EmptyState } from '@/components/layout/EmptyState'
import { PageHeader } from '@/components/layout/PageHeader'
import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useAnswerFollowRequest, useFollowRequests } from '@/hooks/useFollow'
import { timeAgo } from '@/lib/dates'

/** /follow-requests: people who asked to follow you. Accepted followers see your Network lists. */
export function FollowRequestsPage() {
  const requests = useFollowRequests()
  const answer = useAnswerFollowRequest()

  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title="Follow requests"
        description="People you accept can see your Network lists and get your updates in their feed."
        width="max-w-2xl"
      />

      <Card>
        <CardContent>
          {requests.isPending && (
            <div className="space-y-3" aria-label="Loading requests">
              {[0, 1].map((n) => (
                <Skeleton key={n} className="h-12" />
              ))}
            </div>
          )}
          {requests.isError && (
            <p className="text-sm text-destructive">Couldn’t load your requests: {requests.error.message}</p>
          )}
          {requests.data?.length === 0 && (
            <EmptyState icon={UserCheckIcon}>No one is waiting. You’re all caught up.</EmptyState>
          )}
          {requests.data && requests.data.length > 0 && (
            <ul className="divide-y divide-border">
              {requests.data.map((person) => {
                const busy = answer.isPending && answer.variables?.followerId === person.id
                return (
                  <li key={person.id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
                    <Link to={`/u/${person.id}`} className="flex min-w-0 flex-1 items-center gap-3 hover:underline">
                      <UserAvatar name={person.name} avatarUrl={person.avatarUrl} />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{person.name}</span>
                        <span className="block text-xs text-muted-foreground">asked {timeAgo(person.since)}</span>
                      </span>
                    </Link>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        disabled={busy}
                        onClick={() => answer.mutate({ followerId: person.id, name: person.name, accept: true })}
                      >
                        <CheckIcon />
                        Accept
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() => answer.mutate({ followerId: person.id, name: person.name, accept: false })}
                      >
                        <XIcon />
                        Decline
                      </Button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </section>
  )
}
