import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { isApiError } from '@/lib/api'
import { fieldError } from '@/lib/errors'
import { createList, MY_LISTS_KEY, VISIBILITY_LABELS } from '@/lib/lists'
import type { TodoList, Visibility } from '@/lib/types'

import { FieldError } from './FieldError'

// "Group" is added with the full "Who can see this list" selector on the list page.
const CHOICES: Visibility[] = ['personal', 'network', 'public']

export function NewListDialog() {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [visibility, setVisibility] = useState<Visibility>('personal')
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const create = useMutation({
    mutationFn: createList,
    onSuccess: (list) => {
      queryClient.setQueryData<TodoList[]>(MY_LISTS_KEY, (old) => (old ? [...old, list] : [list]))
      void queryClient.invalidateQueries({ queryKey: MY_LISTS_KEY })
      toast.success(`Created “${list.title}”.`)
      setOpen(false)
      navigate(`/lists/${list.id}`)
    },
  })

  function handleOpenChange(next: boolean) {
    setOpen(next)
    if (next) {
      setTitle('')
      setDescription('')
      setVisibility('personal')
      create.reset()
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    create.mutate({ title, description, visibility })
  }

  const limitReached = isApiError(create.error, 'PUBLIC_LIST_LIMIT_REACHED')
  const otherError =
    create.error && !limitReached && !isApiError(create.error, 'VALIDATION_ERROR') ? create.error.message : undefined

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon />
          New list
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>New list</DialogTitle>
            <DialogDescription>Give it a name. You can add tasks and notes next.</DialogDescription>
          </DialogHeader>

          <div className="space-y-2">
            <Label htmlFor="new-list-title">Title</Label>
            <Input
              id="new-list-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="e.g. Books to read"
              maxLength={60}
              autoFocus
              aria-invalid={Boolean(fieldError(create.error, 'title'))}
            />
            <FieldError message={fieldError(create.error, 'title')} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="new-list-description">
              Description <span className="font-normal text-muted-foreground">(optional)</span>
            </Label>
            <Textarea
              id="new-list-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              maxLength={300}
              rows={2}
            />
            <FieldError message={fieldError(create.error, 'description')} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="new-list-visibility">Who can see this list</Label>
            <Select value={visibility} onValueChange={(value) => setVisibility(value as Visibility)}>
              <SelectTrigger id="new-list-visibility" className="w-full" aria-invalid={limitReached}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {CHOICES.map((choice) => (
                  <SelectItem key={choice} value={choice}>
                    {VISIBILITY_LABELS[choice]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {limitReached && <FieldError message={create.error!.message} />}
          </div>

          {otherError && <FieldError message={otherError} />}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? 'Creating…' : 'Create list'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
