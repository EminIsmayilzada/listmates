import { useQuery } from '@tanstack/react-query'
import { NotebookTextIcon, PencilIcon, UserXIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'

import { EmptyState } from '@/components/layout/EmptyState'
import { FollowButton } from '@/components/people/FollowButton'
import { FollowListDialog, type FollowListKind } from '@/components/people/FollowListDialog'
import { PublicListCard } from '@/components/people/PublicListCard'
import { SocialLinksRow } from '@/components/people/SocialLinksRow'
import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/hooks/useAuth'
import { isApiError } from '@/lib/api'
import { PUBLIC_LIST_LIMIT } from '@/lib/lists'
import type { UserProfile } from '@/lib/types'
import { fetchProfile, fetchPublicLists, profileKey, publicListsKey } from '@/lib/users'

/** /profile: your own profile. */
export function OwnProfileRedirect() {
  const { user } = useAuth()
  return user ? <Navigate to={`/u/${user.id}`} replace /> : null
}

/** /u/:userId: a person's profile, Letterboxd style: who they are, then their Public lists. */
export function ProfilePage() {
  const { userId = '' } = useParams()
  const profile = useQuery({ queryKey: profileKey(userId), queryFn: () => fetchProfile(userId) })
  const lists = useQuery({
    queryKey: publicListsKey(userId),
    queryFn: () => fetchPublicLists(userId),
    enabled: profile.isSuccess,
  })

  if (profile.isPending) return <ProfileSkeleton />

  if (profile.isError) {
    // A malformed ID is a 400; to the visitor both mean "no such person".
    const missing = isApiError(profile.error, 'USER_NOT_FOUND') || isApiError(profile.error, 'VALIDATION_ERROR')
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-border bg-card px-6 py-12 text-center">
        <UserXIcon className="size-8 text-muted-foreground" />
        <p className="font-semibold">{missing ? 'This person doesn’t exist' : 'Couldn’t load this profile'}</p>
        <p className="text-sm text-muted-foreground">
          {missing ? 'The link may be wrong, or the account was removed.' : profile.error.message}
        </p>
        {missing ? (
          <Button variant="outline" asChild>
            <Link to="/search">Search people</Link>
          </Button>
        ) : (
          <Button variant="outline" onClick={() => profile.refetch()}>
            Try again
          </Button>
        )}
      </div>
    )
  }

  const person = profile.data
  return (
    <section className="space-y-8">
      <ProfileHeader person={person} />

      <div className="space-y-4">
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="text-base font-semibold">Public lists</h2>
          {lists.data && (
            <span className="text-sm text-muted-foreground">
              {lists.data.length} of {PUBLIC_LIST_LIMIT}
            </span>
          )}
        </div>

        {lists.isPending && (
          <ul className="grid gap-4 sm:grid-cols-2" aria-label="Loading lists">
            {[0, 1].map((n) => (
              <Skeleton key={n} className="h-36 rounded-lg" />
            ))}
          </ul>
        )}
        {lists.isError && <p className="text-sm text-destructive">Couldn’t load the lists: {lists.error.message}</p>}
        {lists.data?.length === 0 && (
          <EmptyState icon={NotebookTextIcon}>
            {person.isMe
              ? 'You have no Public lists yet. Set a list to Public to show it here.'
              : `${person.name} has no Public lists yet.`}
          </EmptyState>
        )}
        {lists.data && lists.data.length > 0 && (
          <ul className="grid gap-4 sm:grid-cols-2">
            {lists.data.map((list, index) => (
              <PublicListCard key={list.id} list={list} index={index} />
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}

function ProfileHeader({ person }: { person: UserProfile }) {
  const [openList, setOpenList] = useState<FollowListKind | null>(null)
  return (
    <div className="relative flex flex-col gap-5 overflow-hidden rounded-lg border border-border bg-card p-6 pt-8 sm:flex-row sm:items-start">
      <span className="absolute inset-x-0 top-0 h-1.5 bg-coral-bright" aria-hidden="true" />
      <UserAvatar
        name={person.name}
        avatarUrl={person.avatarUrl}
        className="size-24 ring-4 ring-coral-soft"
        fallbackClassName="text-2xl"
      />
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-[26px] leading-tight font-bold tracking-[-0.03em] sm:text-[30px]">{person.name}</h1>
          {person.isMe ? (
            <Button variant="outline" asChild>
              <Link to="/settings">
                <PencilIcon />
                Edit profile
              </Link>
            </Button>
          ) : (
            <FollowButton userId={person.id} name={person.name} status={person.followStatus} />
          )}
        </div>
        {person.bio ? (
          <p className="max-w-prose whitespace-pre-line">{person.bio}</p>
        ) : (
          person.isMe && <p className="text-sm text-muted-foreground">Add a short bio in Settings.</p>
        )}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <p className="flex items-center gap-1 text-sm text-muted-foreground">
            <button type="button" className="rounded hover:underline" onClick={() => setOpenList('followers')}>
              <strong className="font-semibold text-foreground">{person.followerCount}</strong>{' '}
              {person.followerCount === 1 ? 'follower' : 'followers'}
            </button>
            <span aria-hidden>·</span>
            <button type="button" className="rounded hover:underline" onClick={() => setOpenList('following')}>
              <strong className="font-semibold text-foreground">{person.followingCount}</strong> following
            </button>
          </p>
          <SocialLinksRow links={person.socialLinks} name={person.name} />
        </div>
      </div>
      <FollowListDialog
        userId={person.id}
        name={person.name}
        isMe={person.isMe}
        kind={openList}
        onClose={() => setOpenList(null)}
      />
    </div>
  )
}

function ProfileSkeleton() {
  return (
    <div className="flex gap-5 rounded-lg border border-border bg-card p-6" aria-label="Loading profile">
      <Skeleton className="size-24 rounded-full" />
      <div className="flex-1 space-y-3">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-4 w-80 max-w-full" />
        <Skeleton className="h-4 w-40" />
      </div>
    </div>
  )
}
