import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { isApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import type { FollowStatus, UserProfile } from '@/lib/types'
import {
  acceptFollowRequest,
  declineFollowRequest,
  FEED_KEY,
  fetchFollowRequests,
  FOLLOW_REQUESTS_KEY,
  followUser,
  profileKey,
  unfollowUser,
} from '@/lib/users'

/** Follow, cancel a request, or unfollow someone; keeps their profile and search results in step. */
export function useFollowAction(userId: string, name: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (action: 'follow' | 'unfollow'): Promise<FollowStatus> => {
      if (action === 'follow') return (await followUser(userId)).followStatus
      return (await unfollowUser(userId)).followStatus
    },
    onSuccess: (status, action) => {
      queryClient.setQueryData<UserProfile>(profileKey(userId), (profile) => {
        if (!profile) return profile
        const lostFollower = profile.followStatus === 'following' && status === 'none'
        return { ...profile, followStatus: status, followerCount: profile.followerCount - (lostFollower ? 1 : 0) }
      })
      if (action === 'follow') toast.success(`Follow request sent to ${name}`)
    },
    onError: (error) => {
      // Someone (or another tab) already changed it: show what is true now.
      if (isApiError(error, 'FOLLOW_ALREADY_EXISTS') || isApiError(error, 'FOLLOW_NOT_FOUND')) {
        toast.info(error.message)
      } else {
        toast.error(errorMessage(error))
      }
    },
    onSettled: () => {
      // Counts, follower lists, search badges and the feed may all change.
      void queryClient.invalidateQueries({ queryKey: ['users'] })
      void queryClient.invalidateQueries({ queryKey: FEED_KEY })
    },
  })
}

/** People waiting for you to accept them. Checked every minute, for the badge. */
export function useFollowRequests() {
  return useQuery({
    queryKey: FOLLOW_REQUESTS_KEY,
    queryFn: fetchFollowRequests,
    refetchInterval: 60_000,
  })
}

/** Accept or decline one request; the person leaves the list at once. */
export function useAnswerFollowRequest() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ followerId, accept }: { followerId: string; name: string; accept: boolean }) =>
      accept ? acceptFollowRequest(followerId) : declineFollowRequest(followerId),
    onSuccess: (_data, { name, accept }) => {
      toast.success(accept ? `${name} now follows you` : `Declined ${name}'s request`)
    },
    onError: (error) => toast.error(errorMessage(error)),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: FOLLOW_REQUESTS_KEY })
      void queryClient.invalidateQueries({ queryKey: ['users'] }) // your follower count and list
    },
  })
}
