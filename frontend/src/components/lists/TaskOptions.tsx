import { CalendarClockIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Calendar } from '@/components/ui/calendar'
import { Label } from '@/components/ui/label'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Switch } from '@/components/ui/switch'
import { toDate, toDay, today } from '@/lib/dates'
import type { Item } from '@/lib/types'
import { cn } from '@/lib/utils'

type Props = {
  item: Item
  onEdit: (changes: Partial<Pick<Item, 'dueDate' | 'repeatDaily'>>) => void
  className?: string
}

/** The owner's menu for one task: pick a due date, and turn "Repeat daily" on or off. */
export function TaskOptions({ item, onEdit, className }: Props) {
  const selected = item.dueDate ? toDate(item.dueDate) : undefined
  const switchId = `repeat-${item.id}`

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Due date and repeat for ${item.text}`}
          className={cn('text-muted-foreground data-[state=open]:bg-muted data-[state=open]:opacity-100', className)}
        >
          <CalendarClockIcon />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-auto p-0">
        <div className="border-b border-border px-3 py-2 text-sm font-medium">Due date</div>
        <Calendar
          mode="single"
          selected={selected}
          defaultMonth={selected}
          disabled={{ before: toDate(today()) }}
          onSelect={(date) => onEdit({ dueDate: date ? toDay(date) : null })}
        />
        <div className="flex items-center justify-between gap-3 border-t border-border px-3 py-2.5">
          <Label htmlFor={switchId} className="flex-col items-start gap-0.5">
            <span>Repeat daily</span>
            <span className="text-xs font-normal text-muted-foreground">Unchecks itself every midnight</span>
          </Label>
          <Switch
            id={switchId}
            checked={item.repeatDaily}
            onCheckedChange={(repeatDaily) => onEdit({ repeatDaily })}
          />
        </div>
        {item.dueDate && (
          <div className="border-t border-border p-1.5">
            <Button variant="ghost" size="sm" className="w-full" onClick={() => onEdit({ dueDate: null })}>
              Remove due date
            </Button>
          </div>
        )}
      </PopoverContent>
    </Popover>
  )
}
