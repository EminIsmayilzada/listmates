import type { LetterResult, WordGuess } from '@/lib/types'

/** Tile and key colours for each result: teal, coral, gray. Letters are bold, so white reads on all three. */
export const RESULT_STYLES: Record<LetterResult, string> = {
  correct: 'border-teal bg-teal text-white',
  present: 'border-coral bg-coral text-white',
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
