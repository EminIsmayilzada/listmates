import { useQuery } from '@tanstack/react-query'

import { fetchGroup, fetchGroups, groupKey, GROUPS_KEY } from '@/lib/groups'

/** The groups you lead or belong to. */
export function useMyGroups() {
  return useQuery({ queryKey: GROUPS_KEY, queryFn: fetchGroups })
}

/** One group with its members and lists; off (enabled false) when there is no group to load. */
export function useGroup(groupId: string | null | undefined, enabled = true) {
  return useQuery({
    queryKey: groupKey(groupId ?? ''),
    queryFn: () => fetchGroup(groupId ?? ''),
    enabled: enabled && Boolean(groupId),
  })
}
