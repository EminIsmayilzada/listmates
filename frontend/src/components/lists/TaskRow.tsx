import { useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { BellRingIcon, CheckIcon, GripVerticalIcon, SparklesIcon, XIcon } from 'lucide-react'
import { useState } from 'react'

import { AssigneeAvatars, AssigneePicker } from '@/components/groups/Assignees'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { ReactionBar, ReactionPicker } from '@/components/social/ReactionBar'
import { MAX_ITEM_TEXT, SERVER_ITEM_ID } from '@/lib/lists'
import type { GroupMember, Item, ReactionCount } from '@/lib/types'
import { cn } from '@/lib/utils'

import { BreakIntoStepsDialog } from './BreakIntoStepsDialog'
import { TaskBadges } from './TaskBadges'
import { TaskOptions } from './TaskOptions'

type Props = {
  listId: string
  item: Item
  editable: boolean
  /** How many more tasks the list can take, for "Break into steps". */
  spaceLeft: number
  onEdit: (changes: Partial<Omit<Item, 'id' | 'missedOn'>>) => void
  onDelete: () => void
  /** Add the accepted AI steps as new tasks right after this one. */
  onAddSteps: (steps: string[]) => void
  /** This task's reactions; undefined when the list can't get reactions (someone else's Personal list). */
  reactions?: ReactionCount[]
  /** Someone else's list: nudge the owner about this missed daily task (shown while item.canNudge). */
  onNudge?: () => void
  nudging?: boolean
  /** Group lists: the group's members, to assign the task to (issue #12). */
  members?: GroupMember[]
}

// Buttons that appear when you point at the task (always shown on phones, which can't hover).
const HOVER_ONLY = 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100 max-sm:opacity-100'

/**
 * One task. The owner can check it off, click the text to edit it, set a due date or
 * "Repeat daily", ask the AI to break it into steps, delete it, or drag it.
 */
export function TaskRow({
  listId,
  item,
  editable,
  spaceLeft,
  onEdit,
  onDelete,
  onAddSteps,
  reactions,
  onNudge,
  nudging = false,
  members,
}: Props) {
  // canNudge is only sent on other people's lists: true means "missed, not nudged yet", false "already nudged".
  const [nudged, setNudged] = useState(false)
  const [editing, setEditing] = useState(false)
  const [stepsOpen, setStepsOpen] = useState(false)
  // The server only knows saved tasks; a new one has a temporary tmp_... id until its save finishes.
  const canBreakIntoSteps = editable && SERVER_ITEM_ID.test(item.id)
  const [draft, setDraft] = useState(item.text)
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: item.id, disabled: !editable })

  function startEditing() {
    setDraft(item.text)
    setEditing(true)
  }

  function finishEditing() {
    setEditing(false)
    const text = draft.trim()
    if (text && text !== item.text) onEdit({ text }) // an empty edit puts the old text back
  }

  const checkboxId = `task-${item.id}`
  const textClass = cn('min-w-0 px-1 py-1.5 text-left break-words', item.done && 'text-muted-foreground line-through')

  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(
        'group flex min-h-11 items-start gap-2 rounded-md px-1 py-0.5 hover:bg-muted/60',
        isDragging && 'relative z-10 bg-card shadow-md ring-2 ring-teal-bright/50',
      )}
    >
      {editable && (
        <button
          ref={setActivatorNodeRef}
          type="button"
          className="mt-1.5 cursor-grab touch-none rounded p-1 text-muted-foreground/60 hover:bg-muted hover:text-muted-foreground active:cursor-grabbing"
          aria-label={`Reorder ${item.text}`}
          {...attributes}
          {...listeners}
        >
          <GripVerticalIcon className="size-4" />
        </button>
      )}

      <Checkbox
        id={checkboxId}
        checked={item.done}
        disabled={!editable}
        onCheckedChange={(checked) => onEdit({ done: checked === true })}
        aria-label={item.done ? `Mark ${item.text} as not done` : `Mark ${item.text} as done`}
        className="mt-2.5 size-5 data-checked:border-teal data-checked:bg-teal"
      />

      <div className="min-w-0 flex-1 pt-0.5">
        {editing ? (
          <Input
            autoFocus
            value={draft}
            maxLength={MAX_ITEM_TEXT}
            onChange={(event) => setDraft(event.target.value)}
            onBlur={finishEditing}
            onKeyDown={(event) => {
              if (event.key === 'Enter') event.currentTarget.blur()
              if (event.key === 'Escape') {
                setDraft(item.text)
                setEditing(false)
              }
            }}
            aria-label="Task text"
            className="my-0.5 h-8"
          />
        ) : editable ? (
          <button type="button" onClick={startEditing} className={cn(textClass, 'block w-full cursor-text rounded')} title="Click to edit">
            {item.text}
          </button>
        ) : (
          <label htmlFor={checkboxId} className={cn(textClass, 'block')}>
            {item.text}
          </label>
        )}
        <TaskBadges item={item} />
        {members && <AssigneeAvatars ids={item.assignees ?? []} members={members} className="mt-1 max-w-full" />}
        {reactions && reactions.length > 0 && (
          <ReactionBar listId={listId} itemId={item.id} reactions={reactions} variant="compact" className="mt-1" />
        )}
      </div>

      {reactions && !editable && SERVER_ITEM_ID.test(item.id) && (
        <ReactionPicker listId={listId} itemId={item.id} reactions={reactions} className={cn('mt-1', HOVER_ONLY)} />
      )}

      {onNudge && (item.canNudge || nudged) && (
        <Button
          variant="outline"
          size="sm"
          className="mt-1.5 shrink-0"
          disabled={!item.canNudge || nudging}
          onClick={() => {
            setNudged(true)
            onNudge()
          }}
          title={item.canNudge ? 'Remind them about this daily task' : 'You already nudged them about this task today'}
        >
          {item.canNudge ? <BellRingIcon /> : <CheckIcon />}
          {item.canNudge ? 'Nudge' : 'Nudged'}
        </Button>
      )}

      {editable && !editing && (
        <div className="mt-1 flex items-center">
          {members && (
            <AssigneePicker
              taskText={item.text}
              members={members}
              value={item.assignees ?? []}
              onChange={(assignees) => onEdit({ assignees })}
              className={(item.assignees ?? []).length > 0 ? undefined : HOVER_ONLY}
            />
          )}
          {reactions && SERVER_ITEM_ID.test(item.id) && (
            <ReactionPicker listId={listId} itemId={item.id} reactions={reactions} className={HOVER_ONLY} />
          )}
          {canBreakIntoSteps && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setStepsOpen(true)}
              aria-label={`Break ${item.text} into steps`}
              title="Break into steps"
              className={cn('text-muted-foreground', HOVER_ONLY)}
            >
              <SparklesIcon />
            </Button>
          )}
          <TaskOptions item={item} onEdit={onEdit} className={HOVER_ONLY} />
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onDelete}
            aria-label={`Delete ${item.text}`}
            className={cn('text-muted-foreground', HOVER_ONLY)}
          >
            <XIcon />
          </Button>
        </div>
      )}

      {canBreakIntoSteps && (
        <BreakIntoStepsDialog
          open={stepsOpen}
          onOpenChange={setStepsOpen}
          listId={listId}
          item={item}
          spaceLeft={spaceLeft}
          onAdd={onAddSteps}
        />
      )}
    </li>
  )
}
