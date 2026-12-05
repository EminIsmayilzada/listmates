import { UserRoundPlusIcon } from 'lucide-react'

import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import type { GroupMember } from '@/lib/types'
import { cn } from '@/lib/utils'

/** The members a group task is assigned to, as small overlapping pictures with their names. */
export function AssigneeAvatars({ ids, members, className }: { ids: string[]; members: GroupMember[]; className?: string }) {
  const people = ids.map((id) => members.find((member) => member.id === id)).filter((member) => member !== undefined)
  if (people.length === 0) return null
  const names = people.map((person) => person.name).join(', ')
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs text-muted-foreground', className)} title={`Assigned to ${names}`}>
      <span className="flex -space-x-1.5">
        {people.slice(0, 4).map((person) => (
          <UserAvatar
            key={person.id}
            name={person.name}
            avatarUrl={person.avatarUrl}
            className="size-5 ring-2 ring-card"
            fallbackClassName="text-[9px]"
          />
        ))}
      </span>
      <span className="truncate">{people.length === 1 ? people[0].name : `${people.length} people`}</span>
    </span>
  )
}

type PickerProps = {
  taskText: string
  members: GroupMember[]
  value: string[]
  onChange: (ids: string[]) => void
  className?: string
}

/** Choose which group members a task is assigned to (issue #12). Each new assignee is notified. */
export function AssigneePicker({ taskText, members, value, onChange, className }: PickerProps) {
  function toggle(id: string, on: boolean) {
    onChange(on ? [...value, id] : value.filter((other) => other !== id))
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Assign ${taskText}`}
          title="Assign to members"
          className={cn('text-muted-foreground data-[state=open]:opacity-100', value.length > 0 && 'text-teal', className)}
        >
          <UserRoundPlusIcon />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 p-2">
        <p className="px-1.5 pb-1.5 text-xs font-medium text-muted-foreground">Assign to</p>
        <ul className="space-y-0.5">
          {members.map((member) => {
            const checkboxId = `assign-${member.id}`
            const checked = value.includes(member.id)
            return (
              <li key={member.id}>
                <label
                  htmlFor={checkboxId}
                  className="flex cursor-pointer items-center gap-2 rounded-md px-1.5 py-1.5 text-sm hover:bg-muted"
                >
                  <Checkbox
                    id={checkboxId}
                    checked={checked}
                    onCheckedChange={(next) => toggle(member.id, next === true)}
                    className="data-checked:border-teal data-checked:bg-teal"
                  />
                  <UserAvatar name={member.name} avatarUrl={member.avatarUrl} className="size-6" fallbackClassName="text-[10px]" />
                  <span className="min-w-0 flex-1 truncate">{member.name}</span>
                  {member.isLeader && <span className="text-xs text-muted-foreground">Leader</span>}
                </label>
              </li>
            )
          })}
        </ul>
      </PopoverContent>
    </Popover>
  )
}
