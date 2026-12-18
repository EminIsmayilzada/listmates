import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2Icon, UsersRoundIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { EmptyState } from '@/components/layout/EmptyState'
import { PageHeader } from '@/components/layout/PageHeader'
import { TaskBadges } from '@/components/lists/TaskBadges'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/ui/skeleton'
import { burstConfetti } from '@/lib/confetti'
import { errorMessage } from '@/lib/errors'
import { fetchList, listKey, saveList } from '@/lib/lists'
import { fetchMyTasks, MY_TASKS_KEY, sectionOf, type TaskSection } from '@/lib/tasks'
import type { MyTask } from '@/lib/types'
import { cn } from '@/lib/utils'

const SECTIONS: { id: TaskSection; title: string; empty: string }[] = [
  { id: 'today', title: 'Today', empty: 'Nothing due today.' },
  { id: 'upcoming', title: 'Upcoming', empty: 'Nothing coming up.' },
  { id: 'none', title: 'No date', empty: 'No tasks without a date.' },
]

/**
 * Check a task off (or back on) from here. PUT replaces a whole list, so the list is loaded fresh
 * first and saved with only this task changed.
 */
async function setTaskDone(task: MyTask, done: boolean) {
  const list = await fetchList(task.listId)
  if (!list.items.some((item) => item.id === task.itemId)) throw new Error('This task was deleted.')
  return saveList({ ...list, items: list.items.map((item) => (item.id === task.itemId ? { ...item, done } : item)) })
}

/** /tasks: your undone tasks and group tasks assigned to you, by due date (issue #13). */
export function MyTasksPage() {
  const queryClient = useQueryClient()
  const tasks = useQuery({ queryKey: MY_TASKS_KEY, queryFn: fetchMyTasks })

  const toggle = useMutation({
    mutationFn: ({ task, done }: { task: MyTask; done: boolean }) => setTaskDone(task, done),
    onMutate: async ({ task, done }) => {
      if (!done) return
      await queryClient.cancelQueries({ queryKey: MY_TASKS_KEY })
      // Done tasks leave this page at once.
      queryClient.setQueryData<MyTask[]>(MY_TASKS_KEY, (list) =>
        list?.filter((other) => !(other.listId === task.listId && other.itemId === task.itemId)),
      )
    },
    onSuccess: (saved, { task, done }) => {
      queryClient.setQueryData(listKey(saved.id), saved)
      if (done) {
        // That was the list's last open task: the row is already gone, so the burst starts mid-page.
        if (saved.items.every((item) => item.done)) burstConfetti()
        toast.success(`Done: ${task.text}`, {
          duration: 6000, // time to reach Undo
          action: { label: 'Undo', onClick: () => toggle.mutate({ task, done: false }) },
        })
      }
    },
    onError: (error) => toast.error(`Couldn't save: ${errorMessage(error, error.message)}`),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: MY_TASKS_KEY })
      void queryClient.invalidateQueries({ queryKey: ['lists', 'mine'] })
    },
  })

  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title="My tasks"
        description="Everything still to do from your lists, and group tasks assigned to you."
        width="max-w-2xl"
      />

      {tasks.isPending && (
        <div className="space-y-3" aria-label="Loading your tasks">
          <Skeleton className="h-6 w-24" />
          <Skeleton className="h-14 w-full rounded-lg" />
          <Skeleton className="h-14 w-full rounded-lg" />
        </div>
      )}

      {tasks.isError && (
        <div className="rounded-lg border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn’t load your tasks: {tasks.error.message}</p>
          <Button variant="outline" onClick={() => tasks.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {tasks.isSuccess && tasks.data.length === 0 && (
        <EmptyState
          icon={CheckCircle2Icon}
          title="All done!"
          action={
            <Button asChild>
              <Link to="/lists">Go to My lists</Link>
            </Button>
          }
        >
          You have no open tasks. Enjoy it, or add some to a list.
        </EmptyState>
      )}

      {tasks.isSuccess &&
        tasks.data.length > 0 &&
        SECTIONS.map((section) => {
          const inSection = tasks.data.filter((task) => sectionOf(task) === section.id)
          // Today is a soft teal panel (one of the color blocks in frontend/DESIGN.md).
          const today = section.id === 'today'
          return (
            <section
              key={section.id}
              className={cn('space-y-2.5', today && 'rounded-lg bg-teal-soft p-3 sm:p-4')}
              aria-labelledby={`tasks-${section.id}`}
            >
              <h2
                id={`tasks-${section.id}`}
                className={cn('flex items-center gap-2 text-base font-semibold', today && 'text-teal-dark')}
              >
                {section.title}
                <span
                  className={cn(
                    'rounded-[4px] px-1.5 text-xs font-bold tabular-nums',
                    today ? 'bg-teal text-white' : 'bg-muted text-muted-foreground',
                  )}
                >
                  {inSection.length}
                </span>
              </h2>
              {inSection.length === 0 ? (
                <p className={cn('text-sm', today ? 'text-ink-muted' : 'text-muted-foreground')}>{section.empty}</p>
              ) : (
                <ul className="divide-y divide-border rounded-lg border border-border bg-card">
                  {inSection.map((task) => (
                    <MyTaskRow
                      key={`${task.listId}/${task.itemId}`}
                      task={task}
                      saving={toggle.isPending && toggle.variables?.task === task}
                      onDone={() => toggle.mutate({ task, done: true })}
                    />
                  ))}
                </ul>
              )}
            </section>
          )
        })}
    </section>
  )
}

function MyTaskRow({ task, saving, onDone }: { task: MyTask; saving: boolean; onDone: () => void }) {
  const checkboxId = `my-task-${task.listId}-${task.itemId}`
  // TaskBadges shows the due date (red when overdue) and "Daily".
  const asItem = { id: task.itemId, text: task.text, done: false, dueDate: task.dueDate, repeatDaily: task.repeatDaily, missedOn: [] }
  return (
    <li className="flex items-start gap-3 px-3 py-2.5">
      <Checkbox
        id={checkboxId}
        checked={false}
        disabled={saving}
        onCheckedChange={(checked) => checked === true && onDone()}
        aria-label={`Mark ${task.text} as done`}
        className="mt-1 size-5 data-checked:border-teal data-checked:bg-teal"
      />
      <div className="min-w-0 flex-1">
        <label htmlFor={checkboxId} className="block break-words">
          {task.text}
        </label>
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
          <Link to={`/lists/${task.listId}`} className="hover:text-foreground hover:underline">
            {task.listTitle}
          </Link>
          {task.groupName && (
            <Link to={`/groups/${task.groupId}`} className="inline-flex items-center gap-1 text-teal-dark hover:underline">
              <UsersRoundIcon className="size-3.5" />
              {task.groupName}
            </Link>
          )}
        </p>
        <div className="-mx-1 mt-1">
          <TaskBadges item={asItem} />
        </div>
      </div>
    </li>
  )
}
