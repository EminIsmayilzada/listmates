import { useRef, type KeyboardEvent } from 'react'

import { cn } from '@/lib/utils'

type Props = {
  puzzle: number[] // the givens (0 = empty)
  board: number[] // what is on the board now
  wrong: ReadonlySet<number>
  selected: number | null
  locked: boolean // solved: nothing can change
  onSelect: (index: number) => void
  onInput: (index: number, value: number) => void // 0 clears the cell
}

const rowOf = (index: number) => Math.floor(index / 9)
const colOf = (index: number) => index % 9
const boxOf = (index: number) => Math.floor(rowOf(index) / 3) * 3 + Math.floor(colOf(index) / 3)

/** Thin lines between cells, thick ink lines between the 3x3 boxes, none at the outer edge. */
function borders(index: number): string {
  const row = rowOf(index)
  const col = colOf(index)
  const right = col === 8 ? '' : col % 3 === 2 ? 'border-r-2 border-r-ink' : 'border-r border-r-line'
  const bottom = row === 8 ? '' : row % 3 === 2 ? 'border-b-2 border-b-ink' : 'border-b border-b-line'
  return `${right} ${bottom}`
}

const MOVES: Record<string, number> = { ArrowUp: -9, ArrowDown: 9, ArrowLeft: -1, ArrowRight: 1 }

/**
 * The 9x9 board. Click a cell (or move with the arrow keys) and type 1-9; Backspace, Delete or 0
 * clears it. Givens are bold and can't be changed. Only the selected cell is in the Tab order.
 */
export function SudokuBoard({ puzzle, board, wrong, selected, locked, onSelect, onInput }: Props) {
  const cells = useRef<(HTMLButtonElement | null)[]>([])
  const peers =
    selected === null
      ? new Set<number>()
      : new Set(
          board
            .map((_, index) => index)
            .filter(
              (index) =>
                rowOf(index) === rowOf(selected) || colOf(index) === colOf(selected) || boxOf(index) === boxOf(selected),
            ),
        )

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (selected === null || event.ctrlKey || event.metaKey || event.altKey) return
    const move = MOVES[event.key]
    if (move !== undefined) {
      event.preventDefault()
      const next = selected + move
      // Left and right stay in the row; up and down stay on the board.
      if (next < 0 || next > 80 || (Math.abs(move) === 1 && rowOf(next) !== rowOf(selected))) return
      onSelect(next)
      cells.current[next]?.focus()
      return
    }
    if (locked) return
    if (/^[1-9]$/.test(event.key)) {
      event.preventDefault()
      onInput(selected, Number(event.key))
    } else if (event.key === 'Backspace' || event.key === 'Delete' || event.key === '0') {
      event.preventDefault()
      onInput(selected, 0)
    }
  }

  return (
    <div
      className="mx-auto grid aspect-square w-full max-w-md grid-cols-9 grid-rows-9 overflow-hidden rounded-md border-2 border-ink bg-card"
      onKeyDown={handleKeyDown}
      role="group"
      aria-label="Sudoku board"
    >
      {board.map((value, index) => {
        const given = puzzle[index] !== 0
        const isWrong = wrong.has(index)
        const isSelected = selected === index
        const state = given ? 'given' : value ? (isWrong ? 'wrong' : 'filled') : 'empty'
        return (
          <button
            key={index}
            ref={(element) => {
              cells.current[index] = element
            }}
            type="button"
            tabIndex={isSelected || (selected === null && index === 0) ? 0 : -1}
            onClick={() => onSelect(index)}
            aria-label={`Row ${rowOf(index) + 1}, column ${colOf(index) + 1}: ${value || 'empty'}${
              given ? ' (given)' : isWrong ? ' (wrong)' : ''
            }`}
            className={cn(
              'relative flex min-h-0 min-w-0 items-center justify-center text-lg outline-none select-none sm:text-2xl',
              borders(index),
              isWrong ? 'bg-destructive/10' : peers.has(index) ? 'bg-teal-soft' : 'bg-card',
              given ? 'font-bold text-ink' : isWrong ? 'font-semibold text-destructive' : 'font-medium text-teal-dark',
              isSelected && 'z-10 bg-teal-light/50 ring-2 ring-teal ring-inset',
              'focus-visible:ring-2 focus-visible:ring-teal focus-visible:ring-inset',
            )}
            data-state={state}
          >
            {value || ''}
          </button>
        )
      })}
    </div>
  )
}
