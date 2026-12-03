import { FlameIcon, TrophyIcon } from 'lucide-react'

/** Current and longest game streak (days in a row with a finished daily game), shown above both games. */
export function StreakBadges({ streak }: { streak: { current: number; longest: number } }) {
  return (
    <div className="flex justify-center gap-3">
      <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2">
        <FlameIcon className="size-5 text-amber-500" aria-hidden="true" />
        <span className="text-sm">
          <span className="font-semibold text-ink">{streak.current}</span>{' '}
          <span className="text-muted-foreground">current streak</span>
        </span>
      </div>
      <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2">
        <TrophyIcon className="size-5 text-teal" aria-hidden="true" />
        <span className="text-sm">
          <span className="font-semibold text-ink">{streak.longest}</span>{' '}
          <span className="text-muted-foreground">longest</span>
        </span>
      </div>
    </div>
  )
}
