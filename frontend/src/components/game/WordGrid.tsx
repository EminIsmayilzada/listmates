import { cn } from '@/lib/utils'
import type { WordGuess } from '@/lib/types'

import { RESULT_LABELS, RESULT_STYLES } from './word-results'

type Props = {
  guesses: WordGuess[]
  /** Letters typed for the next guess (shown in the first empty row). */
  current: string
  length: number
  maxGuesses: number
  finished: boolean
  /** Shake the row being typed (the server refused the guess). */
  shaking: boolean
  onShakeEnd: () => void
}

const TILE = 'flex size-12 items-center justify-center rounded-md border-2 text-2xl font-bold uppercase sm:size-14'

/** The 6 x 5 grid: past guesses coloured by the server's result, the row being typed, empty rows. */
export function WordGrid({ guesses, current, length, maxGuesses, finished, shaking, onShakeEnd }: Props) {
  const positions = Array.from({ length }, (_, index) => index)

  return (
    <div className="flex flex-col items-center gap-1.5">
      {Array.from({ length: maxGuesses }, (_, row) => {
        const guess = guesses[row]
        if (guess) {
          const description = guess.word
            .split('')
            .map((letter, index) => `${letter.toUpperCase()} ${RESULT_LABELS[guess.result[index]]}`)
            .join(', ')
          return (
            <div key={row} className="flex gap-1.5" role="img" aria-label={`Guess ${row + 1}: ${description}`}>
              {positions.map((index) => (
                <div key={index} className={cn(TILE, RESULT_STYLES[guess.result[index]])}>
                  {guess.word[index]}
                </div>
              ))}
            </div>
          )
        }

        const typing = row === guesses.length && !finished
        return (
          <div
            key={row}
            className={cn('flex gap-1.5', typing && shaking && 'animate-shake')}
            onAnimationEnd={typing ? onShakeEnd : undefined}
            aria-label={typing ? `Your guess so far: ${current.toUpperCase() || 'empty'}` : undefined}
            aria-hidden={typing ? undefined : true}
          >
            {positions.map((index) => {
              const letter = typing ? current[index] : undefined
              return (
                <div
                  key={index}
                  className={cn(TILE, 'bg-card text-ink', letter ? 'border-ink/50' : 'border-line')}
                >
                  {letter}
                </div>
              )
            })}
          </div>
        )
      })}
    </div>
  )
}
