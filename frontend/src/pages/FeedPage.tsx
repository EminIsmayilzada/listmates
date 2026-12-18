import { useInfiniteQuery } from '@tanstack/react-query'
import { NewspaperIcon, UserPlusIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { EmptyState } from '@/components/layout/EmptyState'
import { PageHeader } from '@/components/layout/PageHeader'
import { PublicListCard } from '@/components/people/PublicListCard'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useFollowRequests } from '@/hooks/useFollow'
import { FEED_KEY, FEED_PAGE_SIZE, fetchFeedPage } from '@/lib/users'

/** /feed: the Public and Network lists of the people you follow, most recently changed first. */
export function FeedPage() {
  const feed = useInfiniteQuery({
    queryKey: FEED_KEY,
    queryFn: ({ pageParam }) => fetchFeedPage(pageParam),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * FEED_PAGE_SIZE < last.total ? last.page + 1 : undefined),
  })
  const requests = useFollowRequests()
  const waiting = requests.data?.length ?? 0
  const lists = feed.data?.pages.flatMap((page) => page.lists) ?? []

  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title="Feed"
        description="What the people you follow are working on."
        action={
          waiting > 0 && (
            <Button variant="coral" asChild>
              <Link to="/follow-requests">
                <UserPlusIcon />
                Follow requests
                <span className="rounded-[4px] bg-ink px-1.5 text-xs font-bold text-white">{waiting}</span>
              </Link>
            </Button>
          )
        }
        width="max-w-2xl"
      />

      {feed.isPending && (
        <ul className="space-y-4" aria-label="Loading the feed">
          {[0, 1, 2].map((n) => (
            <Skeleton key={n} className="h-40 rounded-lg" />
          ))}
        </ul>
      )}

      {feed.isError && (
        <div className="rounded-lg border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn’t load your feed: {feed.error.message}</p>
          <Button variant="outline" onClick={() => feed.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {feed.isSuccess && lists.length === 0 && (
        <EmptyState
          icon={NewspaperIcon}
          title="Nothing here yet"
          action={
            <Button asChild>
              <Link to="/search">Find people</Link>
            </Button>
          }
        >
          Follow friends to see their Public and Network lists here when they change.
        </EmptyState>
      )}

      {lists.length > 0 && (
        <ul className="space-y-4">
          {lists.map((list, index) => (
            <PublicListCard key={list.id} list={list} index={index} showOwner />
          ))}
        </ul>
      )}

      {feed.hasNextPage && (
        <div className="flex justify-center">
          <Button variant="outline" disabled={feed.isFetchingNextPage} onClick={() => feed.fetchNextPage()}>
            {feed.isFetchingNextPage ? 'Loading…' : 'Show more'}
          </Button>
        </div>
      )}
    </section>
  )
}
