import { SmilePlusIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { useToggleReaction } from '@/hooks/useSocial'
import { LIST_REACTION_EMOJIS, TASK_REACTION_EMOJIS } from '@/lib/social'
import type { ReactionCount } from '@/lib/types'
import { cn } from '@/lib/utils'

type Props = {
  listId: string
  /** null for the list itself. */
  itemId: string | null
  reactions: ReactionCount[]
  /** "full": all six list emojis (the list). "compact": only the used ones (a task; add more with ReactionPicker). */
  variant: 'full' | 'compact'
  className?: string
}

/** Emoji reactions (issue #9). Yours are highlighted; click one again to take it back. */
export function ReactionBar({ listId, itemId, reactions, variant, className }: Props) {
  const toggle = useToggleReaction(listId)
  const byEmoji = new Map(reactions.map((entry) => [entry.emoji, entry]))

  function react(emoji: string) {
    const reacted = byEmoji.get(emoji)?.reacted ?? false
    toggle.mutate({ emoji, itemId, on: !reacted })
  }

  const shown = variant === 'full' ? LIST_REACTION_EMOJIS.map((emoji) => byEmoji.get(emoji) ?? { emoji, count: 0, reacted: false }) : reactions

  return (
    <div className={cn('flex flex-wrap items-center gap-1.5', className)}>
      {shown.map((entry) => (
        <ReactionChip key={entry.emoji} entry={entry} small={variant === 'compact'} onClick={() => react(entry.emoji)} />
      ))}
    </div>
  )
}

function ReactionChip({ entry, small, onClick }: { entry: ReactionCount; small: boolean; onClick: () => void }) {
  const { emoji, count, reacted } = entry
  // Bump the number when it changes (yours or someone else's reaction), not when the page loads.
  // A new key restarts the animation on every change.
  const [seenCount, setSeenCount] = useState(count)
  const [bumps, setBumps] = useState(0)
  if (count !== seenCount) {
    setSeenCount(count)
    setBumps((n) => n + 1)
  }
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={reacted}
      aria-label={`${emoji} ${count} ${count === 1 ? 'reaction' : 'reactions'}${reacted ? ', including yours' : ''}`}
      className={cn(
        'inline-flex items-center gap-1 rounded-full border transition-colors',
        small ? 'h-7 px-2 text-xs' : 'h-8 px-2.5 text-sm',
        reacted
          ? 'border-coral/40 bg-coral-soft font-semibold text-coral-dark'
          : 'border-border bg-card text-muted-foreground hover:bg-muted',
      )}
    >
      <span className={small ? 'text-sm leading-none' : 'text-base leading-none'}>{emoji}</span>
      {count > 0 && (
        <span key={bumps} className={cn('inline-block tabular-nums', bumps > 0 && 'animate-bump')}>
          {count}
        </span>
      )}
    </button>
  )
}

/** The small "add a reaction" button for a task, opening the six task emojis. */
export function ReactionPicker({
  listId,
  itemId,
  reactions,
  className,
}: {
  listId: string
  itemId: string
  reactions: ReactionCount[]
  className?: string
}) {
  const toggle = useToggleReaction(listId)
  const [picking, setPicking] = useState(false)
  const byEmoji = new Map(reactions.map((entry) => [entry.emoji, entry]))

  function react(emoji: string) {
    const reacted = byEmoji.get(emoji)?.reacted ?? false
    toggle.mutate({ emoji, itemId, on: !reacted })
  }

  return (
    <Popover open={picking} onOpenChange={setPicking}>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          className={cn('text-muted-foreground data-[state=open]:opacity-100', className)}
          aria-label="Add a reaction"
          title="Add a reaction"
        >
          <SmilePlusIcon />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-1.5" align="end">
        <div className="flex gap-1">
          {TASK_REACTION_EMOJIS.map((emoji) => {
            const mine = byEmoji.get(emoji)?.reacted ?? false
            return (
              <button
                key={emoji}
                type="button"
                onClick={() => {
                  react(emoji)
                  setPicking(false)
                }}
                className={cn('rounded-md p-1.5 text-lg leading-none hover:bg-muted', mine && 'bg-coral-soft')}
                aria-label={mine ? `Remove your ${emoji} reaction` : `React with ${emoji}`}
                aria-pressed={mine}
              >
                {emoji}
              </button>
            )
          })}
        </div>
      </PopoverContent>
    </Popover>
  )
}
