import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FlameIcon, PartyPopperIcon, TrophyIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { isApiError } from '@/lib/api'
import { errorMessage, fieldError } from '@/lib/errors'
import { fetchWordToday, LEADERBOARD_KEY, sendGuess, WORD_TODAY_KEY } from '@/lib/games'
import type { WordGame } from '@/lib/types'

import { Leaderboard } from './Leaderboard'
import { TodayTasks } from './TodayTasks'
import { WordGrid } from './WordGrid'
import { WordKeyboard } from './WordKeyboard'

/** Is the key press meant for a text field (or a button, which handles Enter and Space itself)? */
function belongsToControl(event: KeyboardEvent): boolean {
  const target = event.target as HTMLElement | null
  if (!target) return false
  if (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return true
  return (event.key === 'Enter' || event.key === ' ') && target.closest('button, a') !== null
}

/**
 * The Daily Word. The server checks every guess and colours it; this page never knows the answer
 * until the game is over (the server only sends it then).
 */
export function DailyWord() {
  const queryClient = useQueryClient()
  const game = useQuery({ queryKey: WORD_TODAY_KEY, queryFn: fetchWordToday })
  const [current, setCurrent] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const [shaking, setShaking] = useState(false)

  const guess = useMutation({
    mutationFn: sendGuess,
    onSuccess: (data) => {
      queryClient.setQueryData(WORD_TODAY_KEY, data)
      setCurrent('')
      if (data.finished) queryClient.invalidateQueries({ queryKey: LEADERBOARD_KEY })
    },
    onError: (error) => {
      if (isApiError(error, 'VALIDATION_ERROR')) {
        setNotice(fieldError(error, 'guess') ?? error.message) // "Not in the word list." ...
        setShaking(true)
        return
      }
      if (isApiError(error, 'GAME_ALREADY_FINISHED')) {
        // Finished in another tab: show the finished game.
        setCurrent('')
        queryClient.invalidateQueries({ queryKey: WORD_TODAY_KEY })
      }
      toast.error(errorMessage(error, "Couldn't send your guess. Please try again."))
    },
  })

  const data = game.data
  const playing = data !== undefined && !data.finished
  const { mutate: submit, isPending: sending } = guess

  const handleKey = useCallback(
    (key: string) => {
      if (!data || data.finished || sending) return
      if (key === 'Enter') {
        submit(current) // even a short guess: the server answers "Guesses are 5 letters."
        return
      }
      setNotice(null)
      if (key === 'Backspace') {
        setCurrent((typed) => typed.slice(0, -1))
      } else if (/^[a-z]$/i.test(key)) {
        setCurrent((typed) => (typed.length < data.length ? typed + key.toLowerCase() : typed))
      }
    },
    [data, sending, submit, current],
  )

  // The physical keyboard, while a game is being played.
  useEffect(() => {
    if (!playing) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || belongsToControl(event)) return
      if (event.key === 'Enter' || event.key === 'Backspace' || /^[a-z]$/i.test(event.key)) {
        event.preventDefault()
        handleKey(event.key)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [playing, handleKey])

  if (game.isPending) return <DailyWordSkeleton />

  if (game.isError) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center">
        <p className="mb-3 text-muted-foreground">Couldn't load today's word game: {game.error.message}</p>
        <Button variant="outline" onClick={() => game.refetch()}>
          Try again
        </Button>
      </div>
    )
  }

  const today = game.data
  return (
    <div className="space-y-5">
      <Streaks streak={today.streak} />

      <p role="status" aria-live="polite" className="min-h-6 text-center text-sm font-medium text-ink">
        {notice}
      </p>

      <WordGrid
        guesses={today.guesses}
        current={current}
        length={today.length}
        maxGuesses={today.maxGuesses}
        finished={today.finished}
        shaking={shaking}
        onShakeEnd={() => setShaking(false)}
      />

      {today.finished ? (
        <div className="space-y-4">
          <ResultCard game={today} />
          <TodayTasks />
          <Leaderboard maxGuesses={today.maxGuesses} />
        </div>
      ) : (
        <WordKeyboard guesses={today.guesses} disabled={sending} onKey={handleKey} />
      )}
    </div>
  )
}

function Streaks({ streak }: { streak: WordGame['streak'] }) {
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

function ResultCard({ game }: { game: WordGame }) {
  const tries = game.guesses.length
  return (
    <section className="rounded-xl bg-ink px-5 py-6 text-center text-white">
      {game.solved ? (
        <>
          <PartyPopperIcon className="mx-auto mb-2 size-8 text-teal-soft" aria-hidden="true" />
          <h2 className="text-2xl font-bold">
            Solved in {tries} {tries === 1 ? 'guess' : 'guesses'}!
          </h2>
          <p className="mt-1 text-teal-soft">{game.score} points · come back tomorrow for a new word</p>
        </>
      ) : (
        <>
          <p className="text-sm tracking-wide text-teal-soft uppercase">Today's word was</p>
          <h2 className="mt-1 text-3xl font-bold tracking-widest uppercase">{game.answer}</h2>
          <p className="mt-2 text-teal-soft">Your streak still counts. Try again tomorrow!</p>
        </>
      )}
    </section>
  )
}

function DailyWordSkeleton() {
  return (
    <div className="flex flex-col items-center gap-1.5" aria-label="Loading today's word game">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <Skeleton key={row} className="h-12 w-[16.5rem] sm:h-14 sm:w-[19rem]" />
      ))}
    </div>
  )
}
