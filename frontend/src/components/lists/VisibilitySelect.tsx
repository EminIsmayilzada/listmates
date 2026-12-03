import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { VISIBILITY_HINTS, VISIBILITY_LABELS } from '@/lib/lists'
import type { Visibility } from '@/lib/types'

import { FieldError } from './FieldError'

type Props = {
  id: string
  value: Visibility
  onChange: (value: Visibility) => void
  /** Shown in red under the selector, e.g. the 409 PUBLIC_LIST_LIMIT_REACHED message. */
  error?: string
  disabled?: boolean
}

/**
 * "Who can see this list": Personal, Network or Public, each with a one-line explanation.
 *
 * Group is offered only for a list that is already a group list: picking a group needs the
 * groups API (issue #12), which adds the choice for users who are in a group.
 */
export function VisibilitySelect({ id, value, onChange, error, disabled }: Props) {
  const choices: Visibility[] = value === 'group' ? ['personal', 'network', 'public', 'group'] : ['personal', 'network', 'public']
  const errorId = `${id}-error`

  return (
    <div className="space-y-1.5">
      <Select value={value} onValueChange={(next) => onChange(next as Visibility)} disabled={disabled}>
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
