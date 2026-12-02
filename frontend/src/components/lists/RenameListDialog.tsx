import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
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
import { Label } from '@/components/ui/label'
import { isApiError } from '@/lib/api'
import { fieldError } from '@/lib/errors'
import { listKey, MY_LISTS_KEY, replaceList } from '@/lib/lists'
import type { TodoList } from '@/lib/types'

import { FieldError } from './FieldError'

type Props = {
  list: TodoList | null
  onOpenChange: (open: boolean) => void
}

export function RenameListDialog({ list, onOpenChange }: Props) {
  return (
    <Dialog open={list !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        {/* Keyed by list, so the form starts fresh for each list */}
        {list && <RenameForm key={list.id} list={list} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

function RenameForm({ list, onDone }: { list: TodoList; onDone: () => void }) {
  const [title, setTitle] = useState(list.title)
  const queryClient = useQueryClient()

  const rename = useMutation({
    mutationFn: (newTitle: string) => replaceList(list, { title: newTitle }),
    onSuccess: (updated) => {
      queryClient.setQueryData<TodoList[]>(MY_LISTS_KEY, (old) =>
        old?.map((item) => (item.id === updated.id ? updated : item)),
      )
      queryClient.setQueryData(listKey(updated.id), updated)
      toast.success('List renamed.')
      onDone()
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (title.trim() === list.title) return onDone()
    rename.mutate(title)
  }

  const titleError = fieldError(rename.error, 'title')
  const otherError = rename.error && !isApiError(rename.error, 'VALIDATION_ERROR') ? rename.error.message : undefined

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <DialogHeader>
        <DialogTitle>Rename list</DialogTitle>
        <DialogDescription>Only the title changes; tasks and notes stay the same.</DialogDescription>
      </DialogHeader>
      <div className="space-y-2">
        <Label htmlFor="rename-list-title">Title</Label>
        <Input
          id="rename-list-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          maxLength={60}
          autoFocus
          aria-invalid={Boolean(titleError)}
        />
        <FieldError message={titleError} />
      </div>
      {otherError && <FieldError message={otherError} />}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={rename.isPending}>
          {rename.isPending ? 'Saving…' : 'Save'}
        </Button>
      </DialogFooter>
    </form>
  )
}
