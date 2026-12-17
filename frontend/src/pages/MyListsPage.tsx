import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  TouchSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import { arrayMove, rectSortingStrategy, SortableContext, sortableKeyboardCoordinates } from '@dnd-kit/sortable'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { NotebookTextIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { HeaderTag, PageHeader } from '@/components/layout/PageHeader'
import { DeleteListDialog } from '@/components/lists/DeleteListDialog'
import { ListCard } from '@/components/lists/ListCard'
import { NewListDialog } from '@/components/lists/NewListDialog'
import { RenameListDialog } from '@/components/lists/RenameListDialog'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { WeatherWidget } from '@/components/weather/WeatherWidget'
import { fetchMyLists, MY_LISTS_KEY, PUBLIC_LIST_LIMIT, reorderLists } from '@/lib/lists'
import type { TodoList } from '@/lib/types'

export function MyListsPage() {
  const queryClient = useQueryClient()
  const lists = useQuery({ queryKey: MY_LISTS_KEY, queryFn: fetchMyLists })
  const [renaming, setRenaming] = useState<TodoList | null>(null)
  const [deleting, setDeleting] = useState<TodoList | null>(null)

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 150, tolerance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  // Move the card at once, then save. If saving fails, put the old order back.
  const reorder = useMutation({
    mutationFn: (ordered: TodoList[]) => reorderLists(ordered.map((list) => list.id)),
    onMutate: async (ordered) => {
      await queryClient.cancelQueries({ queryKey: MY_LISTS_KEY })
      const previous = queryClient.getQueryData<TodoList[]>(MY_LISTS_KEY)
      queryClient.setQueryData(MY_LISTS_KEY, ordered)
      return { previous }
    },
    onError: (error, _ordered, context) => {
      queryClient.setQueryData(MY_LISTS_KEY, context?.previous)
      toast.error(`Couldn't save the new order: ${error.message}`)
    },
    onSuccess: (saved) => queryClient.setQueryData(MY_LISTS_KEY, saved),
  })

  function handleDragEnd({ active, over }: DragEndEvent) {
    const current = lists.data
    if (!current || !over || active.id === over.id) return
    const from = current.findIndex((list) => list.id === active.id)
    const to = current.findIndex((list) => list.id === over.id)
    reorder.mutate(arrayMove(current, from, to))
  }

  const publicCount = lists.data?.filter((list) => list.visibility === 'public').length ?? 0

  return (
    <section className="space-y-6">
      <PageHeader
        title="My lists"
        description={
          lists.data &&
          lists.data.length > 0 && (
            <p>
              {lists.data.length} {lists.data.length === 1 ? 'list' : 'lists'} ·{' '}
              <HeaderTag>
                {publicCount} of {PUBLIC_LIST_LIMIT} Public
              </HeaderTag>{' '}
              · drag ⠿ to reorder
            </p>
          )
        }
        action={<NewListDialog triggerVariant="coral" />}
      />

      <WeatherWidget />

      {lists.isPending && <ListGridSkeleton />}

      {lists.isError && (
        <div className="rounded-xl border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn't load your lists: {lists.error.message}</p>
          <Button variant="outline" onClick={() => lists.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {lists.data?.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
          <NotebookTextIcon className="size-8 text-teal" />
          <p className="font-semibold">No lists yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Make your first list: books to read, a trip plan, or your daily habits.
          </p>
        </div>
      )}

      {lists.data && lists.data.length > 0 && (
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
          <SortableContext items={lists.data.map((list) => list.id)} strategy={rectSortingStrategy}>
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {lists.data.map((list) => (
                <ListCard key={list.id} list={list} onRename={setRenaming} onDelete={setDeleting} />
              ))}
            </ul>
          </SortableContext>
        </DndContext>
      )}

      <RenameListDialog list={renaming} onOpenChange={(open) => !open && setRenaming(null)} />
      <DeleteListDialog list={deleting} onOpenChange={(open) => !open && setDeleting(null)} />
    </section>
  )
}

function ListGridSkeleton() {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-label="Loading lists">
      {[0, 1, 2].map((n) => (
        <li key={n} className="space-y-3 rounded-xl border border-border bg-card p-4">
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-5 w-24" />
        </li>
      ))}
    </ul>
  )
}
