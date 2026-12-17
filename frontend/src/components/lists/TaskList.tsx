import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  TouchSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
  type Modifier,
} from '@dnd-kit/core'
import { SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { PlusIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/hooks/useAuth'
import { useListItems } from '@/hooks/useListItems'
import { useNudge } from '@/hooks/useSocial'
import { calendarConnectUrl, currentPath, takeCalendarPrompt, UNVERIFIED_APP_HINT } from '@/lib/calendar'
import { burstConfetti } from '@/lib/confetti'
import { MAX_ITEM_TEXT, MAX_ITEMS } from '@/lib/lists'
import type { GroupMember, Item, ReactionCount, TodoList } from '@/lib/types'

import { TaskRow } from './TaskRow'

// Tasks only move up and down.
const restrictToVerticalAxis: Modifier = ({ transform }) => ({ ...transform, x: 0 })

type Props = {
  list: TodoList
  editable: boolean
  /** Reactions per task id, when the list can get reactions; tasks nobody reacted to are missing. */
  itemReactions?: Record<string, ReactionCount[]>
  /** Group lists: the members tasks can be assigned to. */
  members?: GroupMember[]
}

/** The list's tasks, with an "Add a task" box at the bottom for the owner. */
export function TaskList({ list, editable, itemReactions, members }: Props) {
  const { addItem, insertItemsAfter, editItem, deleteItem, moveItem } = useListItems(list.id)
  const nudge = useNudge(list.id)
  const { user } = useAuth()
  const [text, setText] = useState('')

  function handleEdit(itemId: string, changes: Partial<Omit<Item, 'id' | 'missedOn'>>) {
    editItem(itemId, changes)
    // Checking the last open task finishes the list: confetti from that task's checkbox.
    const finishesList =
      changes.done === true && list.items.every((item) => item.done || item.id === itemId)
    if (finishesList) burstConfetti(document.getElementById(`task-${itemId}`))
    // Due dates go to the list owner's Google Calendar. If that's you and Calendar isn't connected,
    // say so once per browser (the reconnect banner covers a refused token).
    const ownerWithoutCalendar =
      user !== null && user.id === list.ownerId && !user.calendarConnected && !user.googleReconnectNeeded
    if (changes.dueDate && ownerWithoutCalendar && takeCalendarPrompt()) {
      toast('Connect Google Calendar to see this task in your calendar', {
        description: UNVERIFIED_APP_HINT,
        duration: 15_000,
        action: { label: 'Connect', onClick: () => window.location.assign(calendarConnectUrl(currentPath())) },
      })
    }
  }

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 150, tolerance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  function handleDragEnd({ active, over }: DragEndEvent) {
    if (over && active.id !== over.id) moveItem(String(active.id), String(over.id))
  }

  function handleAdd(event: FormEvent) {
    event.preventDefault()
    const trimmed = text.trim()
    if (!trimmed) return
    addItem(trimmed)
    setText('')
  }

  const full = list.items.length >= MAX_ITEMS
  const done = list.items.filter((item) => item.done).length

  return (
    <div className="space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">Tasks</h2>
        {list.items.length > 0 && (
          <span className="text-sm text-muted-foreground">
            {done} of {list.items.length} done
          </span>
        )}
      </div>

      {list.items.length === 0 && (
        <p className="text-sm text-muted-foreground">
          {editable ? 'No tasks yet. Add your first one below.' : 'No tasks yet.'}
        </p>
      )}

      {list.items.length > 0 && (
        <DndContext
          sensors={sensors}
          collisionDetection={closestCenter}
          modifiers={[restrictToVerticalAxis]}
          onDragEnd={handleDragEnd}
        >
          <SortableContext items={list.items.map((item) => item.id)} strategy={verticalListSortingStrategy}>
            <ul className="-mx-1 space-y-0.5">
              {list.items.map((item) => (
                <TaskRow
                  key={item.id}
                  listId={list.id}
                  item={item}
                  editable={editable}
                  spaceLeft={MAX_ITEMS - list.items.length}
                  onEdit={(changes) => handleEdit(item.id, changes)}
                  onDelete={() => deleteItem(item.id)}
                  onAddSteps={(steps) => insertItemsAfter(item.id, steps)}
                  reactions={itemReactions && (itemReactions[item.id] ?? [])}
                  onNudge={editable ? undefined : (emoji) => nudge.mutate({ itemId: item.id, emoji })}
                  nudging={nudge.isPending && nudge.variables.itemId === item.id}
                  members={members}
                />
              ))}
            </ul>
          </SortableContext>
        </DndContext>
      )}

      {editable && (
        <form onSubmit={handleAdd} className="flex gap-2">
          <Input
            value={text}
            onChange={(event) => setText(event.target.value)}
            maxLength={MAX_ITEM_TEXT}
            placeholder={full ? `A list can have at most ${MAX_ITEMS} tasks` : 'Add a task'}
            disabled={full}
            aria-label="New task"
          />
          <Button type="submit" disabled={full || !text.trim()}>
            <PlusIcon />
            Add
          </Button>
        </form>
      )}
    </div>
  )
}
