import { ArrowDownIcon, ArrowUpIcon, EqualIcon } from 'lucide-react'
import type { ReactNode } from 'react'

type Props = {
  label: string
  /** The number to show; null shows a dash (e.g. no completion rate when nothing was due). */
  value: number | null
  previous: number | null
  /** e.g. "October": the month `previous` belongs to. */
  previousMonth: string
  /** Shown after the value, e.g. "%" or " days". */
  unit?: string
  /** How the change is written, e.g. "pts" for a percentage. Default: no unit. */
  changeUnit?: string
  hint?: ReactNode
}

/**
 * One number of the report, with an arrow comparing it with the month before.
 * For every stat on the report more is better, so up is teal and down is red;
 * the arrow and the signed number say the same without colour.
 */
export function StatCard({ label, value, previous, previousMonth, unit = '', changeUnit = '', hint }: Props) {
  return (
    <li className="flex flex-col gap-1 rounded-lg border border-border bg-card p-4">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-3xl font-bold tracking-[-0.03em] text-ink">
        {value === null ? '–' : `${value}${unit}`}
      </span>
      <Change value={value} previous={previous} previousMonth={previousMonth} changeUnit={changeUnit} />
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </li>
  )
}

function Change({
  value,
  previous,
  previousMonth,
  changeUnit,
}: {
  value: number | null
  previous: number | null
  previousMonth: string
  changeUnit: string
}) {
  if (value === null || previous === null) {
    return <span className="text-xs text-muted-foreground">Nothing to compare with {previousMonth}</span>
  }
  const change = value - previous
  const amount = `${Math.abs(change)}${changeUnit ? ` ${changeUnit}` : ''}`

  if (change === 0) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
        <EqualIcon className="size-3.5" aria-hidden="true" />
        Same as {previousMonth}
      </span>
    )
  }
  if (change > 0) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-dark">
        <ArrowUpIcon className="size-3.5" aria-hidden="true" />
        <span>
          <span className="sr-only">Up </span>+{amount} vs {previousMonth}
        </span>
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 text-xs font-semibold text-destructive">
      <ArrowDownIcon className="size-3.5" aria-hidden="true" />
      <span>
        <span className="sr-only">Down </span>−{amount} vs {previousMonth}
      </span>
    </span>
  )
}
