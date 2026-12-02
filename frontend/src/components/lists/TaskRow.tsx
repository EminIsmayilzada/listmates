import { useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { GripVerticalIcon, XIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { MAX_ITEM_TEXT } from '@/lib/lists'
import type { Item } from '@/lib/types'
import { cn } from '@/lib/utils'

type Props = {
  item: Item
  editable: boolean
  onEdit: (changes: Partial<Omit<Item, 'id'>>) => void
  onDelete: () => void
}

/** One task. The owner can check it off, click the text to edit it, delete it, or drag it. */
export function TaskRow({ item, editable, onEdit, onDelete }: Props) {
  const [editing, setEditing] = useState(false)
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

  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(
        'group flex min-h-11 items-center gap-2 rounded-lg px-1 hover:bg-muted/60',
        isDragging && 'relative z-10 bg-card shadow-md ring-2 ring-teal/40',
      )}
    >
      {editable && (
        <button
          ref={setActivatorNodeRef}
          type="button"
          className="cursor-grab touch-none rounded p-1 text-muted-foreground/60 hover:bg-muted hover:text-muted-foreground active:cursor-grabbing"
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
        className="size-5 data-checked:border-teal data-checked:bg-teal"
      />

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
          className="h-8 flex-1"
        />
      ) : editable ? (
        <button
          type="button"
          onClick={startEditing}
          className={cn(
            'min-w-0 flex-1 cursor-text rounded px-1 py-1.5 text-left break-words',
            item.done && 'text-muted-foreground line-through',
          )}
          title="Click to edit"
        >
          {item.text}
        </button>
      ) : (
        <label
          htmlFor={checkboxId}
          className={cn('min-w-0 flex-1 px-1 py-1.5 break-words', item.done && 'text-muted-foreground line-through')}
        >
          {item.text}
        </label>
      )}

      {editable && !editing && (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onDelete}
          aria-label={`Delete ${item.text}`}
          className="text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100 max-sm:opacity-100"
        >
          <XIcon />
        </Button>
      )}
    </li>
  )
}
