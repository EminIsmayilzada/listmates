import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useState, type ComponentProps, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { FieldError } from '@/components/lists/FieldError'
import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import { Skeleton } from '@/components/ui/skeleton'
import { isApiError } from '@/lib/api'
import { errorMessage, fieldError } from '@/lib/errors'
import { createGroup, groupKey, GROUPS_KEY, MAX_GROUP_NAME } from '@/lib/groups'
import { fetchFollowers, followersKey } from '@/lib/users'

/** "New group": a name and some of the people who follow you (accepted). You become its leader. */
type Props = {
  userId: string
  /** "coral" when the button sits on the teal PageHeader band. */
  triggerVariant?: ComponentProps<typeof Button>['variant']
}

export function NewGroupDialog({ userId, triggerVariant }: Props) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [memberIds, setMemberIds] = useState<string[]>([])
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const followers = useQuery({ queryKey: followersKey(userId), queryFn: () => fetchFollowers(userId), enabled: open })

  const create = useMutation({
    mutationFn: createGroup,
    onSuccess: (group) => {
      queryClient.setQueryData(groupKey(group.id), group)
      void queryClient.invalidateQueries({ queryKey: GROUPS_KEY, exact: true })
      toast.success(`Created “${group.name}”.`)
      setOpen(false)
      navigate(`/groups/${group.id}`)
    },
  })

  function handleOpenChange(next: boolean) {
    setOpen(next)
    if (next) {
      setName('')
      setMemberIds([])
      create.reset()
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    create.mutate({ name: name.trim(), memberIds })
  }

  // A follower who unfollowed meanwhile comes back as memberIds[n]: name them.
  const memberErrors = isApiError(create.error, 'VALIDATION_ERROR')
    ? (create.error.details ?? []).filter((detail) => detail.field?.startsWith('memberIds')).map((detail) => detail.message)
    : []
  const otherError = create.error && !isApiError(create.error, 'VALIDATION_ERROR') ? errorMessage(create.error) : undefined

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant={triggerVariant}>
          <PlusIcon />
          New group
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>New group</DialogTitle>
            <DialogDescription>
              Pick people who follow you. Everyone in the group can see and edit its group lists.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-2">
            <Label htmlFor="new-group-name">Name</Label>
            <Input
              id="new-group-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. SE project team"
              maxLength={MAX_GROUP_NAME}
              autoFocus
              aria-invalid={Boolean(fieldError(create.error, 'name'))}
            />
            <FieldError message={fieldError(create.error, 'name')} />
          </div>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">
              Members{' '}
              <span className="font-normal text-muted-foreground">
                {memberIds.length > 0 ? `(${memberIds.length} chosen)` : '(optional)'}
              </span>
            </legend>
            {followers.isPending && (
              <div className="space-y-2" aria-label="Loading your followers">
                <Skeleton className="h-9 w-full" />
                <Skeleton className="h-9 w-full" />
              </div>
            )}
            {followers.isError && (
              <p className="text-sm text-muted-foreground">Couldn’t load your followers: {followers.error.message}</p>
            )}
            {followers.isSuccess && followers.data.length === 0 && (
              <p className="rounded-lg border border-dashed border-border px-3 py-4 text-sm text-muted-foreground">
                Nobody follows you yet, so you can only make a group of one for now.{' '}
                <Link to="/search" className="text-teal-dark hover:underline" onClick={() => setOpen(false)}>
                  Find people
                </Link>
              </p>
            )}
            {followers.isSuccess && followers.data.length > 0 && (
              <ul className="max-h-60 space-y-0.5 overflow-y-auto rounded-lg border border-border p-1">
                {followers.data.map((person) => {
                  const checkboxId = `new-group-member-${person.id}`
                  const checked = memberIds.includes(person.id)
                  return (
                    <li key={person.id}>
                      <label
                        htmlFor={checkboxId}
                        className="flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-muted"
                      >
                        <Checkbox
                          id={checkboxId}
                          checked={checked}
                          onCheckedChange={(next) =>
                            setMemberIds((ids) => (next === true ? [...ids, person.id] : ids.filter((id) => id !== person.id)))
                          }
                          className="data-checked:border-teal data-checked:bg-teal"
                        />
                        <UserAvatar name={person.name} avatarUrl={person.avatarUrl} className="size-7" fallbackClassName="text-xs" />
                        <span className="truncate">{person.name}</span>
                      </label>
                    </li>
                  )
                })}
              </ul>
            )}
            {memberErrors.map((message) => (
              <FieldError key={message} message={message} />
            ))}
          </fieldset>

          {otherError && <FieldError message={otherError} />}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={create.isPending || !name.trim()}>
              {create.isPending ? 'Creating…' : 'Create group'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
