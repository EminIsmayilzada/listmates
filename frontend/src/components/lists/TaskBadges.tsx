import { AlertCircleIcon, CalendarIcon, RepeatIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { addDays, describeDay, today } from '@/lib/dates'
import type { Item } from '@/lib/types'
import { cn } from '@/lib/utils'

/** Small labels under a task: its due date, "Daily", and "Missed yesterday". */
export function TaskBadges({ item }: { item: Item }) {
  const now = today()
  const overdue = item.dueDate !== null && item.dueDate < now && !item.done
  const missedYesterday = item.missedOn.includes(addDays(now, -1))

  if (!item.dueDate && !item.repeatDaily && !missedYesterday) return null

  return (
    <div className="flex flex-wrap gap-1.5 px-1 pb-1">
      {item.dueDate && (
        <Badge
          className={cn(
            overdue ? 'bg-destructive/10 text-destructive' : 'bg-teal-soft text-teal-dark',
            item.done && 'opacity-60',
          )}
        >
          <CalendarIcon />
          {overdue ? 'Overdue' : 'Due'} {describeDay(item.dueDate)}
        </Badge>
      )}
      {item.repeatDaily && (
        <Badge className="bg-[#E3EAF4] text-[#34598A]">
          <RepeatIcon />
          Daily
        </Badge>
      )}
      {missedYesterday && (
        <Badge className="bg-destructive text-white">
          <AlertCircleIcon />
          Missed yesterday
        </Badge>
      )}
    </div>
  )
}
