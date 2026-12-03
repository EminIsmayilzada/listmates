import { useQuery } from '@tanstack/react-query'
import { Loader2Icon, PlusIcon, RefreshCwIcon, SparklesIcon, XIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { breakIntoSteps } from '@/lib/ai'
import { isApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { MAX_ITEM_TEXT, MAX_ITEMS } from '@/lib/lists'
import type { Item } from '@/lib/types'

import { FieldError } from './FieldError'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  listId: string
  item: Item
  /** How many more tasks the list can take (MAX_ITEMS minus the tasks it has). */
  spaceLeft: number
  onAdd: (steps: string[]) => void
}

/**
 * "Break into steps": the AI suggests smaller steps for one saved task. The owner edits them, then
 * adds them as new tasks right after it. Nothing is saved until "Add N steps".
 */
export function BreakIntoStepsDialog({ open, onOpenChange, listId, item, spaceLeft, onAdd }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        {/* Mounted only while open, so every opening asks the AI again */}
        <StepsPanel
          listId={listId}
          item={item}
          spaceLeft={spaceLeft}
          onCancel={() => onOpenChange(false)}
          onAdd={(steps) => {
            onAdd(steps)
            onOpenChange(false)
          }}
        />
      </DialogContent>
    </Dialog>
  )
}

type PanelProps = Omit<Props, 'open' | 'onOpenChange'> & { onCancel: () => void }

function StepsPanel({ listId, item, spaceLeft, onCancel, onAdd }: PanelProps) {
  const suggestion = useQuery({
    queryKey: ['break-into-steps', listId, item.id],
    queryFn: async () => {
      try {
        return await breakIntoSteps(listId, item.id)
      } catch (error) {
        // AI_UNAVAILABLE is explained inside the dialog; anything else is unexpected.
        if (!isApiError(error, 'AI_UNAVAILABLE')) toast.error(`Couldn't get steps: ${errorMessage(error)}`)
        throw error
      }
    },
    retry: false, // each try is a slow AI call; the user decides with "Try again"
    gcTime: 0, // forget the suggestion when the dialog closes
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
  const retry = () => void suggestion.refetch()

  let body
  if (suggestion.isFetching) {
    body = (
      <div role="status" className="flex items-center justify-center gap-2 py-8 text-muted-foreground">
        <Loader2Icon className="size-4 animate-spin" />
        Thinking of steps…
      </div>
    )
  } else if (suggestion.isError) {
    body = (
      <div role="alert" className="rounded-lg bg-muted px-3 py-4 text-center text-muted-foreground">
        {isApiError(suggestion.error, 'AI_UNAVAILABLE')
          ? suggestion.error.message
          : "Couldn't get suggestions for this task."}
      </div>
    )
  } else if (suggestion.data) {
    // Keyed by the answer, so "Try again" replaces the edited steps with the new ones.
    return (
      <>
        <Header task={item.text} />
        <StepsEditor
          key={suggestion.dataUpdatedAt}
          initialSteps={suggestion.data.steps}
          spaceLeft={spaceLeft}
          onCancel={onCancel}
          onRetry={retry}
          onAdd={onAdd}
        />
      </>
    )
  }

  return (
    <>
      <Header task={item.text} />
      {body}
      <Footer onCancel={onCancel} onRetry={retry} retryDisabled={suggestion.isFetching} addCount={0} />
    </>
  )
}

function Header({ task }: { task: string }) {
  return (
    <DialogHeader>
      <DialogTitle className="flex items-center gap-2">
        <SparklesIcon className="size-4 text-teal" />
        Break into steps
      </DialogTitle>
      <DialogDescription className="break-words">
        Smaller steps for “{task}”. Edit them, then add them as tasks right after this one.
      </DialogDescription>
    </DialogHeader>
  )
}

type Step = { key: string; text: string }

type EditorProps = {
  initialSteps: string[]
  spaceLeft: number
  onCancel: () => void
  onRetry: () => void
  onAdd: (steps: string[]) => void
}

function StepsEditor({ initialSteps, spaceLeft, onCancel, onRetry, onAdd }: EditorProps) {
  const [steps, setSteps] = useState<Step[]>(() =>
    initialSteps.map((text) => ({ key: crypto.randomUUID(), text: text.slice(0, MAX_ITEM_TEXT) })),
  )
  const [newKey, setNewKey] = useState<string | null>(null) // the step just added gets the focus

  const texts = steps.map((step) => step.text.trim()).filter(Boolean)
  const tooMany = texts.length > spaceLeft

  function addStep() {
    const key = crypto.randomUUID()
    setSteps((current) => [...current, { key, text: '' }])
    setNewKey(key)
  }

  return (
    <>
      {steps.length === 0 ? (
        <p className="text-muted-foreground">No steps left. Add one, or try again for new suggestions.</p>
      ) : (
        <ol className="space-y-2">
          {steps.map((step, index) => (
            <li key={step.key} className="flex items-center gap-2">
              <span className="w-5 shrink-0 text-right text-muted-foreground">{index + 1}.</span>
              <Input
                value={step.text}
                maxLength={MAX_ITEM_TEXT}
                autoFocus={step.key === newKey}
                onChange={(event) => {
                  const text = event.target.value
                  setSteps((current) => current.map((s) => (s.key === step.key ? { ...s, text } : s)))
                }}
                aria-label={`Step ${index + 1}`}
                className="h-8"
              />
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => setSteps((current) => current.filter((s) => s.key !== step.key))}
                aria-label={`Remove step ${index + 1}`}
                className="text-muted-foreground"
              >
                <XIcon />
              </Button>
            </li>
          ))}
        </ol>
      )}

      <Button variant="ghost" size="sm" onClick={addStep} className="justify-self-start">
        <PlusIcon />
        Add step
      </Button>

      {tooMany && (
        <FieldError
          message={
            spaceLeft <= 0
              ? `This list already has ${MAX_ITEMS} tasks, the most it can have.`
              : `A list can have at most ${MAX_ITEMS} tasks, so you can add ${spaceLeft} more. Remove some steps.`
          }
        />
      )}

      <Footer
        onCancel={onCancel}
        onRetry={onRetry}
        addCount={texts.length}
        addDisabled={tooMany}
        onAdd={() => onAdd(texts)}
      />
    </>
  )
}

type FooterProps = {
  onCancel: () => void
  onRetry: () => void
  retryDisabled?: boolean
  addCount: number
  addDisabled?: boolean
  onAdd?: () => void
}

function Footer({ onCancel, onRetry, retryDisabled, addCount, addDisabled, onAdd }: FooterProps) {
  return (
    <DialogFooter>
      <Button variant="outline" onClick={onCancel}>
        Cancel
      </Button>
      <Button variant="outline" onClick={onRetry} disabled={retryDisabled}>
        <RefreshCwIcon />
        Try again
      </Button>
      <Button onClick={onAdd} disabled={!onAdd || addCount === 0 || addDisabled}>
        {!onAdd ? 'Add steps' : addCount === 1 ? 'Add 1 step' : `Add ${addCount} steps`}
      </Button>
    </DialogFooter>
  )
}
