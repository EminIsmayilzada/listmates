import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCheckIcon, DeleteIcon, Loader2Icon, PartyPopperIcon } from 'lucide-react'
import { useEffect, useState, type MouseEvent } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/hooks/useAuth'
import { isApiError } from '@/lib/api'
import { errorMessage, fieldError } from '@/lib/errors'
import { checkSudoku, fetchSudokuToday, SUDOKU_TODAY_KEY } from '@/lib/games'
import { loadBoard, saveBoard } from '@/lib/sudoku-storage'
import type { SudokuGame } from '@/lib/types'

import { StreakBadges } from './StreakBadges'
import { SudokuBoard } from './SudokuBoard'
import { TodayTasks } from './TodayTasks'

/** Today's Sudoku. The server keeps the solution; "Check" asks it which filled cells are wrong. */
export function DailySudoku() {
  const { user } = useAuth()
  const game = useQuery({ queryKey: SUDOKU_TODAY_KEY, queryFn: fetchSudokuToday })

  if (game.isPending || !user) return <SudokuSkeleton />
  if (game.isError) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center">
        <p className="mb-3 text-muted-foreground">Couldn't load today's Sudoku: {game.error.message}</p>
        <Button variant="outline" onClick={() => game.refetch()}>
          Try again
        </Button>
      </div>
    )
  }
  // A new day (or another user) starts with a fresh board.
  return <SudokuPlay key={`${user.id}:${game.data.date}`} game={game.data} userId={user.id} />
}

// Pad buttons must not take focus from the board, so typing on a keyboard keeps working after a tap.
const keepFocus = (event: MouseEvent) => event.preventDefault()

function SudokuPlay({ game, userId }: { game: SudokuGame; userId: string }) {
  const queryClient = useQueryClient()
  const [board, setBoard] = useState(() => loadBoard(userId, game.date, game.puzzle) ?? game.puzzle)
  const [selected, setSelected] = useState<number | null>(null)
  const [wrong, setWrong] = useState<ReadonlySet<number>>(new Set())

  useEffect(() => saveBoard(userId, game.date, board), [userId, game.date, board])

  const check = useMutation({
    mutationFn: checkSudoku,
    onSuccess: async ({ data, message }) => {
      setWrong(new Set(data.wrongCells))
      if (data.solved) {
        await queryClient.invalidateQueries({ queryKey: SUDOKU_TODAY_KEY }) // score and streak
        toast.success(message)
      } else if (data.wrongCells.length > 0) {
        toast.error(message)
      } else {
        toast(message)
      }
    },
    onError: (error) => {
      if (isApiError(error, 'GAME_ALREADY_FINISHED')) {
        queryClient.invalidateQueries({ queryKey: SUDOKU_TODAY_KEY }) // solved in another tab
      }
      toast.error(fieldError(error, 'grid') ?? errorMessage(error, "Couldn't check your board. Please try again."))
    },
  })

  const locked = game.finished
  const filled = board.filter(Boolean).length

  function input(index: number, value: number) {
    if (locked || game.puzzle[index] !== 0) return
    setBoard((before) => before.map((old, at) => (at === index ? value : old)))
    setWrong((before) => {
      if (!before.has(index)) return before
      const after = new Set(before)
      after.delete(index)
      return after
    })
  }

  const canType = !locked && selected !== null && game.puzzle[selected] === 0

  return (
    <div className="space-y-5">
      <StreakBadges streak={game.streak} />

      <SudokuBoard
        puzzle={game.puzzle}
        board={board}
        wrong={wrong}
        selected={selected}
        locked={locked}
        onSelect={setSelected}
        onInput={input}
      />

      {locked ? (
        <div className="space-y-4">
          <SolvedCard game={game} />
          <TodayTasks />
        </div>
      ) : (
        <>
          <div className="mx-auto grid max-w-md grid-cols-5 gap-1.5" aria-label="Number pad">
            {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((digit) => (
              <button
                key={digit}
                type="button"
                className="h-11 rounded-md bg-line text-lg font-semibold text-ink transition-colors hover:bg-line/70 disabled:opacity-50"
                onMouseDown={keepFocus}
                onClick={() => selected !== null && input(selected, digit)}
                disabled={!canType}
              >
                {digit}
              </button>
            ))}
            <button
              type="button"
              className="flex h-11 items-center justify-center rounded-md bg-line text-ink transition-colors hover:bg-line/70 disabled:opacity-50"
              onMouseDown={keepFocus}
              onClick={() => selected !== null && input(selected, 0)}
              disabled={!canType}
              aria-label="Clear cell"
            >
              <DeleteIcon className="size-5" />
            </button>
          </div>

          <div className="mx-auto flex max-w-md flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              {filled}/81 filled · {game.checks} {game.checks === 1 ? 'check' : 'checks'} so far
              <span className="block text-xs">Every check after the first costs 5 points.</span>
            </p>
            <Button onClick={() => check.mutate(board)} disabled={check.isPending}>
              {check.isPending ? <Loader2Icon className="animate-spin" /> : <CheckCheckIcon />}
              Check
            </Button>
          </div>
        </>
      )}
    </div>
  )
}

function SolvedCard({ game }: { game: SudokuGame }) {
  return (
    <section className="rounded-xl bg-ink px-5 py-6 text-center text-white">
      <PartyPopperIcon className="mx-auto mb-2 size-8 text-teal-soft" aria-hidden="true" />
      <h2 className="text-2xl font-bold">Sudoku solved!</h2>
      <p className="mt-1 text-teal-soft">
        {game.score} points · {game.checks} {game.checks === 1 ? 'check' : 'checks'} · {game.streak.current}-day
        streak
      </p>
    </section>
  )
}

function SudokuSkeleton() {
  return (
    <div className="space-y-5" aria-label="Loading today's Sudoku">
      <Skeleton className="mx-auto h-11 w-72" />
      <Skeleton className="mx-auto aspect-square w-full max-w-md" />
    </div>
  )
}
