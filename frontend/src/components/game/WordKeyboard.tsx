import { DeleteIcon } from 'lucide-react'
import type { MouseEvent } from 'react'

import { cn } from '@/lib/utils'
import type { WordGuess } from '@/lib/types'

import { bestResults, RESULT_LABELS, RESULT_STYLES } from './word-results'

const ROWS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm']

// A click must not move focus to the key: otherwise the physical Enter key would also "click"
// the last key pressed. Keyboard users can still Tab to the keys.
const keepFocus = (event: MouseEvent) => event.preventDefault()

type Props = {
  guesses: WordGuess[]
  disabled: boolean
  onKey: (key: string) => void // a letter, "Enter" or "Backspace"
}

/** The on-screen QWERTY keyboard. 10 keys fit in a row on a 360 px wide phone. */
export function WordKeyboard({ guesses, disabled, onKey }: Props) {
  const best = bestResults(guesses)
  const keyClass =
    'flex h-12 min-w-0 flex-1 items-center justify-center rounded-md text-sm font-semibold uppercase select-none ' +
    'transition-colors disabled:opacity-50 sm:h-14 sm:text-base'

  return (
    <div className="mx-auto flex w-full max-w-lg flex-col gap-1.5" aria-label="Keyboard">
      {ROWS.map((letters, row) => (
        <div key={letters} className={cn('flex gap-1', row === 1 && 'px-[5%]')}>
          {row === 2 && (
            <button
              type="button"
              className={cn(keyClass, 'flex-[1.6] bg-line text-xs text-ink hover:bg-line/70 sm:text-sm')}
              onMouseDown={keepFocus}
              onClick={() => onKey('Enter')}
              disabled={disabled}
            >
              Enter
            </button>
          )}
          {letters.split('').map((letter) => {
            const result = best.get(letter)
            return (
              <button
                key={letter}
                type="button"
                className={cn(keyClass, result ? RESULT_STYLES[result] : 'bg-line text-ink hover:bg-line/70')}
                onMouseDown={keepFocus}
                onClick={() => onKey(letter)}
                disabled={disabled}
                aria-label={result ? `${letter.toUpperCase()}, ${RESULT_LABELS[result]}` : letter.toUpperCase()}
              >
                {letter}
              </button>
            )
          })}
          {row === 2 && (
            <button
              type="button"
              className={cn(keyClass, 'flex-[1.6] bg-line text-ink hover:bg-line/70')}
              onMouseDown={keepFocus}
              onClick={() => onKey('Backspace')}
              disabled={disabled}
              aria-label="Backspace"
            >
              <DeleteIcon className="size-5" />
            </button>
          )}
        </div>
      ))}
    </div>
  )
}
