import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BellIcon, CheckIcon, FlameIcon, Loader2Icon, TrophyIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { isApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { fetchLeaderboard, LEADERBOARD_KEY, remindPlayer } from '@/lib/games'
import type { LeaderboardRow } from '@/lib/types'
import { initials } from '@/lib/utils'

const REFRESH_MS = 60_000

/** Today's results for you and the people you follow, refreshed every minute. */
export function Leaderboard({ maxGuesses }: { maxGuesses: number }) {
  const board = useQuery({ queryKey: LEADERBOARD_KEY, queryFn: fetchLeaderboard, refetchInterval: REFRESH_MS })
  // People reminded from this page keep a disabled "Reminded" button (the server then says canRemind: false).
  const [reminded, setReminded] = useState<ReadonlySet<string>>(new Set())
  const markReminded = (userId: string) => setReminded((before) => new Set(before).add(userId))

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4 sm:p-5">
      <h3 className="flex items-center gap-2 font-semibold">
        <TrophyIcon className="size-5 text-teal" aria-hidden="true" />
        Today's leaderboard
      </h3>

      {board.isPending && (
        <div className="space-y-2" aria-label="Loading the leaderboard">
          {[0, 1, 2].map((n) => (
            <Skeleton key={n} className="h-12 w-full" />
          ))}
        </div>
      )}

      {board.isError && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted-foreground">Couldn't load the leaderboard: {board.error.message}</p>
          <Button variant="outline" size="sm" onClick={() => board.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {board.data && (
        <>
          <ol className="divide-y divide-border">
            {board.data.map((row) => (
              <PlayerRow
                key={row.userId}
                row={row}
                maxGuesses={maxGuesses}
                reminded={reminded.has(row.userId)}
                onReminded={() => markReminded(row.userId)}
              />
            ))}
          </ol>
          {board.data.length === 1 && (
            <p className="text-sm text-muted-foreground">
              Follow your friends to see how they did, and remind them to play.
            </p>
          )}
        </>
      )}
    </section>
  )
}

function outcome(row: LeaderboardRow, maxGuesses: number): string {
  if (row.solved) return `${row.guessesUsed}/${maxGuesses}`
  if (row.finished) return `X/${maxGuesses}`
  if (row.played) return 'Playing'
  return 'Not played'
}

type RowProps = {
  row: LeaderboardRow
  maxGuesses: number
  reminded: boolean
  onReminded: () => void
}

function PlayerRow({ row, maxGuesses, reminded, onReminded }: RowProps) {
  return (
    <li className="flex items-center gap-3 py-2.5">
      <Avatar className="size-9 shrink-0">
        {row.avatarUrl && <AvatarImage src={row.avatarUrl} alt="" referrerPolicy="no-referrer" />}
        <AvatarFallback className="bg-teal text-white">{initials(row.name)}</AvatarFallback>
      </Avatar>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">
          {row.name}
          {row.isMe && <span className="text-muted-foreground"> (you)</span>}
        </p>
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className={row.solved ? 'font-semibold text-emerald-700' : undefined}>{outcome(row, maxGuesses)}</span>
          {row.score !== null && <span>· {row.score} pts</span>}
        </p>
      </div>
      <span
        className="inline-flex shrink-0 items-center gap-0.5 text-sm font-medium text-ink"
        title={`${row.currentStreak}-day streak`}
      >
        <FlameIcon className="size-4 text-amber-500" aria-hidden="true" />
        {row.currentStreak}
        <span className="sr-only">-day streak</span>
      </span>
      {(row.canRemind || reminded) && <RemindButton row={row} reminded={reminded} onReminded={onReminded} />}
    </li>
  )
}

function RemindButton({ row, reminded, onReminded }: Omit<RowProps, 'maxGuesses'>) {
  const queryClient = useQueryClient()

  const remind = useMutation({
    mutationFn: () => remindPlayer(row.userId),
    onSuccess: (result) => {
      onReminded()
      toast.success(`Reminder sent to ${result.name}.`)
    },
    onError: (error) => {
      // Not really errors: already reminded today (e.g. from another tab), or they started playing
      // meanwhile. The refetch below then shows them as playing and hides the button.
      if (isApiError(error, 'REMINDER_ALREADY_SENT')) {
        onReminded()
        toast.info(error.message)
        return
      }
      if (isApiError(error, 'ALREADY_PLAYED')) {
        toast.info(error.message)
        return
      }
      toast.error(errorMessage(error, "Couldn't send the reminder. Please try again."))
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: LEADERBOARD_KEY }),
  })

  if (reminded) {
    return (
      <Button size="sm" variant="ghost" disabled className="shrink-0">
        <CheckIcon />
        Reminded
      </Button>
    )
  }
  return (
    <Button
      size="sm"
      variant="outline"
      className="shrink-0"
      onClick={() => remind.mutate()}
      disabled={remind.isPending}
      aria-label={`Remind ${row.name} to play`}
    >
      {remind.isPending ? <Loader2Icon className="animate-spin" /> : <BellIcon />}
      Remind
    </Button>
  )
}
