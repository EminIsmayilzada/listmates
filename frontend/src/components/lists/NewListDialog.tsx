import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useState, type ComponentProps, type FormEvent } from 'react'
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
import { Textarea } from '@/components/ui/textarea'
import { isApiError } from '@/lib/api'
import { fieldError } from '@/lib/errors'
import { GROUPS_KEY } from '@/lib/groups'
import { createList, MY_LISTS_KEY } from '@/lib/lists'
import type { TodoList, Visibility } from '@/lib/types'

import { FieldError } from './FieldError'
import { VisibilitySelect } from './VisibilitySelect'

type Props = {
  /** Opened from a group's page: the list starts as a Group list of this group. */
  group?: { id: string; name: string }
  /** "coral" when the button sits on the teal PageHeader band. */
  triggerVariant?: ComponentProps<typeof Button>['variant']
}

export function NewListDialog({ group, triggerVariant }: Props) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [visibility, setVisibility] = useState<Visibility>(group ? 'group' : 'personal')
  const [groupId, setGroupId] = useState<string | null>(group?.id ?? null)
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const create = useMutation({
    mutationFn: createList,
    onSuccess: (list) => {
      queryClient.setQueryData<TodoList[]>(MY_LISTS_KEY, (old) => (old ? [...old, list] : [list]))
      void queryClient.invalidateQueries({ queryKey: MY_LISTS_KEY })
      if (list.visibility === 'group') void queryClient.invalidateQueries({ queryKey: GROUPS_KEY })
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
      setVisibility(group ? 'group' : 'personal')
      setGroupId(group?.id ?? null)
      create.reset()
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    create.mutate({ title, description, visibility, groupId })
  }

  const limitReached = isApiError(create.error, 'PUBLIC_LIST_LIMIT_REACHED')
  const otherError =
    create.error && !limitReached && !isApiError(create.error, 'VALIDATION_ERROR') ? create.error.message : undefined

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant={triggerVariant}>
          <PlusIcon />
          {group ? 'New group list' : 'New list'}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{group ? `New list in ${group.name}` : 'New list'}</DialogTitle>
            <DialogDescription>
              {group
                ? 'Every member of the group can see it and change its tasks.'
                : 'Give it a name. You can add tasks and notes next.'}
            </DialogDescription>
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
            <VisibilitySelect
              id="new-list-visibility"
              value={visibility}
              groupId={groupId}
              onChange={(next, nextGroupId) => {
                setVisibility(next)
                setGroupId(nextGroupId)
                if (limitReached) create.reset() // the red message goes when you pick something else
              }}
              error={limitReached ? create.error?.message : (fieldError(create.error, 'groupId') ?? undefined)}
            />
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
