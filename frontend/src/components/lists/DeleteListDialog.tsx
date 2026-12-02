import { useMutation, useQueryClient } from '@tanstack/react-query'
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
import { deleteList, listKey, MY_LISTS_KEY } from '@/lib/lists'
import type { TodoList } from '@/lib/types'

import { FieldError } from './FieldError'

type Props = {
  list: TodoList | null
  onOpenChange: (open: boolean) => void
}

export function DeleteListDialog({ list, onOpenChange }: Props) {
  const queryClient = useQueryClient()

  const remove = useMutation({
    mutationFn: (target: TodoList) => deleteList(target.id),
    onSuccess: (_data, target) => {
      queryClient.setQueryData<TodoList[]>(MY_LISTS_KEY, (old) => old?.filter((item) => item.id !== target.id))
      queryClient.removeQueries({ queryKey: listKey(target.id) })
      toast.success(`Deleted “${target.title}”.`)
      onOpenChange(false)
    },
  })

  function handleOpenChange(open: boolean) {
    if (!open) remove.reset()
    onOpenChange(open)
  }

  return (
    <Dialog open={list !== null} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete “{list?.title}”?</DialogTitle>
          <DialogDescription>
            The list, its {list?.items.length ?? 0} {list?.items.length === 1 ? 'task' : 'tasks'} and its notes are
            deleted for good. This can't be undone.
          </DialogDescription>
        </DialogHeader>
        {remove.error && <FieldError message={remove.error.message} />}
        <DialogFooter>
          <Button variant="outline" onClick={() => handleOpenChange(false)}>
            Cancel
          </Button>
          <Button variant="destructive" disabled={remove.isPending} onClick={() => list && remove.mutate(list)}>
            {remove.isPending ? 'Deleting…' : 'Delete list'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
