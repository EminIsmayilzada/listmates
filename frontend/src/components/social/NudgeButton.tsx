import { BellRingIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { NUDGE_EMOJIS } from '@/lib/social'
import { cn } from '@/lib/utils'

type Props = {
  /** From the server: true while this missed daily task can be nudged about today. */
  canNudge?: boolean
  nudging: boolean
  onNudge: (emoji: string) => void
  className?: string
}

/**
 * "Nudge" on a friend's missed daily task (issue #10). It opens the nudge emojis; picking one sends
 * the nudge with it. Afterwards the button stays as "Nudged" with that emoji until the page reloads.
 */
export function NudgeButton({ canNudge, nudging, onNudge, className }: Props) {
  const [open, setOpen] = useState(false)
  const [sent, setSent] = useState<string | null>(null)

  if (!canNudge && sent === null) return null

  if (!canNudge) {
    return (
      <Button
        variant="outline"
        size="sm"
        disabled
        className={cn('shrink-0', className)}
        title="You already nudged them about this task today"
      >
        <span className="text-base leading-none" aria-hidden="true">
          {sent}
        </span>
        Nudged
      </Button>
    )
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          disabled={nudging}
          className={cn('shrink-0 data-[state=open]:border-coral/50 data-[state=open]:bg-coral-soft', className)}
          title="Remind them about this daily task"
        >
          <BellRingIcon />
          Nudge
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-2" align="end">
        <p className="px-1 pb-1.5 text-xs font-medium text-muted-foreground">Nudge them with…</p>
        <div className="flex gap-1">
          {NUDGE_EMOJIS.map(({ emoji, label }) => (
            <button
              key={emoji}
              type="button"
              onClick={() => {
                setSent(emoji)
                setOpen(false)
                onNudge(emoji)
              }}
              className="rounded-md p-1.5 text-xl leading-none transition-transform hover:scale-110 hover:bg-coral-soft active:scale-95 motion-reduce:transition-none motion-reduce:hover:scale-100"
              aria-label={`Nudge with ${emoji}: ${label}`}
              title={label}
            >
              {emoji}
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  )
}
