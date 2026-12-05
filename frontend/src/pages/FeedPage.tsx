import { useInfiniteQuery } from '@tanstack/react-query'
import { NewspaperIcon, UserPlusIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Feed</h1>
          <p className="text-sm text-muted-foreground">What the people you follow are working on.</p>
        </div>
        {waiting > 0 && (
          <Button variant="outline" asChild>
            <Link to="/follow-requests">
              <UserPlusIcon />
              Follow requests
              <span className="rounded-full bg-destructive px-1.5 text-xs font-semibold text-white">{waiting}</span>
            </Link>
          </Button>
        )}
      </div>

      {feed.isPending && (
        <ul className="space-y-4" aria-label="Loading the feed">
          {[0, 1, 2].map((n) => (
            <Skeleton key={n} className="h-40 rounded-xl" />
          ))}
        </ul>
      )}

      {feed.isError && (
        <div className="rounded-xl border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn’t load your feed: {feed.error.message}</p>
          <Button variant="outline" onClick={() => feed.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {feed.isSuccess && lists.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
          <NewspaperIcon className="size-8 text-teal" />
          <p className="font-semibold">Nothing here yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Follow friends to see their Public and Network lists here when they change.
          </p>
          <Button asChild>
            <Link to="/search">Find people</Link>
          </Button>
        </div>
      )}

      {lists.length > 0 && (
        <ul className="space-y-4">
          {lists.map((list) => (
            <PublicListCard key={list.id} list={list} showOwner />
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
