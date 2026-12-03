import { useQuery } from '@tanstack/react-query'
import { ChevronRightIcon, PartyPopperIcon, RepeatIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { fetchTodayTasks, TODAY_TASKS_KEY } from '@/lib/games'

/** "You have N to-dos due today": shown after the word game, each linking to its list. */
export function TodayTasks() {
  const tasks = useQuery({ queryKey: TODAY_TASKS_KEY, queryFn: fetchTodayTasks })

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4 sm:p-5">
      {tasks.isPending && (
        <div className="space-y-2" aria-label="Loading today's to-dos">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-10 w-full" />
        </div>
      )}

      {tasks.isError && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted-foreground">Couldn't load today's to-dos: {tasks.error.message}</p>
          <Button variant="outline" size="sm" onClick={() => tasks.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {tasks.data?.length === 0 && (
        <div className="flex items-start gap-3">
          <PartyPopperIcon className="mt-0.5 size-5 shrink-0 text-teal" />
          <div>
            <h3 className="font-semibold">Nothing due today</h3>
            <p className="text-sm text-muted-foreground">Your to-do lists are clear. Enjoy the rest of your day!</p>
          </div>
        </div>
      )}

      {tasks.data && tasks.data.length > 0 && (
        <>
          <h3 className="font-semibold">
            You have {tasks.data.length} {tasks.data.length === 1 ? 'to-do' : 'to-dos'} due today
          </h3>
          <ul className="divide-y divide-border">
            {tasks.data.map((task) => (
              <li key={`${task.listId}-${task.itemId}`}>
                <Link
                  to={`/lists/${task.listId}`}
                  className="-mx-2 flex items-center gap-3 rounded-md px-2 py-2.5 hover:bg-muted"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{task.text}</span>
                    <span className="block truncate text-xs text-muted-foreground">{task.listTitle}</span>
                  </span>
                  {task.repeatDaily && (
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-teal-soft px-2 py-0.5 text-xs text-teal-dark">
                      <RepeatIcon className="size-3" aria-hidden="true" />
                      Daily
                    </span>
                  )}
                  <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
