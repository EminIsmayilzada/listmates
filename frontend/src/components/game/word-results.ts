import type { LetterResult, WordGuess } from '@/lib/types'

/** Tile and key colours for each result: green, yellow, gray (text colour chosen for contrast). */
export const RESULT_STYLES: Record<LetterResult, string> = {
  correct: 'border-emerald-600 bg-emerald-600 text-white',
  present: 'border-amber-400 bg-amber-400 text-ink',
  absent: 'border-slate-500 bg-slate-500 text-white',
}

/** For screen readers: the colour's meaning. */
export const RESULT_LABELS: Record<LetterResult, string> = {
  correct: 'in the right place',
  present: 'in the word, wrong place',
  absent: 'not in the word',
}

const RANK: Record<LetterResult, number> = { absent: 0, present: 1, correct: 2 }

/** Each letter's best result so far, for the keyboard: correct beats present beats absent. */
export function bestResults(guesses: WordGuess[]): Map<string, LetterResult> {
  const best = new Map<string, LetterResult>()
  for (const guess of guesses) {
    guess.word.split('').forEach((letter, index) => {
      const result = guess.result[index]
      const known = best.get(letter)
      if (known === undefined || RANK[result] > RANK[known]) best.set(letter, result)
    })
  }
  return best
}
