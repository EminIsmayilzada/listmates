import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useMyGroups } from '@/hooks/useGroups'
import { VISIBILITY_HINTS, VISIBILITY_LABELS } from '@/lib/lists'
import type { Visibility } from '@/lib/types'

import { FieldError } from './FieldError'

type Props = {
  id: string
  value: Visibility
  /** The list's group when value is "group". */
  groupId: string | null
  /** groupId is set only for "group" (the first of your groups if you didn't pick one yet). */
  onChange: (value: Visibility, groupId: string | null) => void
  /** Shown in red under the selector, e.g. the 409 PUBLIC_LIST_LIMIT_REACHED message. */
  error?: string
  disabled?: boolean
}

/**
 * "Who can see this list": Personal, Network, Public, each with a one-line explanation, and
 * Group (with a second selector for which group) for people who are in at least one group.
 */
export function VisibilitySelect({ id, value, groupId, onChange, error, disabled }: Props) {
  const groups = useMyGroups().data ?? []
  const canPickGroup = groups.length > 0
  const choices: Visibility[] =
    value === 'group' || canPickGroup ? ['personal', 'network', 'public', 'group'] : ['personal', 'network', 'public']
  const errorId = `${id}-error`
  const groupName = groups.find((group) => group.id === groupId)?.name ?? 'A group'

  function pick(next: Visibility) {
    if (next !== 'group') onChange(next, null)
    else onChange('group', groupId ?? groups[0]?.id ?? null)
  }

  return (
    <div className="space-y-1.5">
      <Select value={value} onValueChange={(next) => pick(next as Visibility)} disabled={disabled}>
        <SelectTrigger
          id={id}
          className="w-full"
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : `${id}-hint`}
        >
          <SelectValue>{VISIBILITY_LABELS[value]}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {choices.map((choice) => (
            <SelectItem key={choice} value={choice} className="py-1.5">
              <span className="flex flex-col items-start">
                <span>{VISIBILITY_LABELS[choice]}</span>
                <span className="text-xs text-muted-foreground">{VISIBILITY_HINTS[choice]}</span>
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {value === 'group' && (
        <Select
          value={groupId ?? undefined}
          onValueChange={(next) => onChange('group', next)}
          disabled={disabled || !canPickGroup}
        >
          <SelectTrigger className="w-full" aria-label="Which group">
            <SelectValue placeholder="Choose a group">{groupId ? groupName : undefined}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {groups.map((group) => (
              <SelectItem key={group.id} value={group.id}>
                {group.name}
                <span className="text-xs text-muted-foreground">
                  {group.memberCount} {group.memberCount === 1 ? 'member' : 'members'}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}

      {error ? (
        <FieldError id={errorId} message={error} />
      ) : (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {VISIBILITY_HINTS[value]}
        </p>
      )}
    </div>
  )
}
