import { MessageCircleIcon, Trash2Icon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { UserAvatar } from '@/components/people/UserAvatar'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useAddComment, useComments, useDeleteComment } from '@/hooks/useSocial'
import { timeAgo } from '@/lib/dates'
import { errorMessage, fieldError } from '@/lib/errors'
import { MAX_COMMENT_LENGTH } from '@/lib/social'
import type { Item, ListComment } from '@/lib/types'

type Props = {
  listId: string
  ownerId: string
  /** The list's tasks, to name the task a comment is about. */
  items: Item[]
  viewerId: string
}

/** Comments on a list (issue #8). Anyone who can see the list can comment; you can delete your own. */
export function CommentsSection({ listId, ownerId, items, viewerId }: Props) {
  const comments = useComments(listId, true)
  const add = useAddComment(listId)
  const remove = useDeleteComment(listId)
  const [text, setText] = useState('')
  const taskText = new Map(items.map((item) => [item.id, item.text]))

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const trimmed = text.trim()
    if (!trimmed) return
    add.mutate(trimmed, { onSuccess: () => setText('') })
  }

  const count = comments.data?.length ?? 0
  const addError = add.isError ? (fieldError(add.error, 'text') ?? errorMessage(add.error)) : undefined

  return (
    <div className="space-y-4">
      <h2 className="flex items-baseline gap-2 text-base font-semibold">
        Comments
        {count > 0 && <span className="text-sm font-normal text-muted-foreground">{count}</span>}
      </h2>

      {comments.isPending && (
        <div className="space-y-3" aria-label="Loading comments">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-2/3" />
        </div>
      )}

      {comments.isError && (
        <p className="text-sm text-muted-foreground">
          Couldn’t load the comments: {comments.error.message}{' '}
          <button type="button" className="text-teal-dark underline-offset-2 hover:underline" onClick={() => comments.refetch()}>
            Try again
          </button>
        </p>
      )}

      {comments.isSuccess && count === 0 && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <MessageCircleIcon className="size-4" />
          No comments yet. Say something nice!
        </p>
      )}

      {count > 0 && (
        <ul className="space-y-4">
          {comments.data?.map((comment) => (
            <CommentRow
              key={comment.id}
              comment={comment}
              task={comment.itemId ? taskText.get(comment.itemId) : undefined}
              canDelete={comment.author?.id === viewerId || ownerId === viewerId}
              deleting={remove.isPending && remove.variables === comment.id}
              onDelete={() => remove.mutate(comment.id)}
            />
          ))}
        </ul>
      )}

      <form onSubmit={handleSubmit} className="space-y-2">
        <Textarea
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            if (add.isError) add.reset()
          }}
          onKeyDown={(event) => {
            // Ctrl/Cmd + Enter posts, like most comment boxes.
            if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) handleSubmit(event)
          }}
          maxLength={MAX_COMMENT_LENGTH}
          rows={2}
          placeholder="Write a comment"
          aria-label="New comment"
          aria-invalid={addError ? true : undefined}
          aria-describedby="comment-help"
        />
        <div className="flex items-center justify-between gap-3">
          <p id="comment-help" className={addError ? 'text-sm text-destructive' : 'text-xs text-muted-foreground'}>
            {addError ?? `${text.length}/${MAX_COMMENT_LENGTH}`}
          </p>
          <Button type="submit" size="sm" disabled={add.isPending || !text.trim()}>
            {add.isPending ? 'Posting…' : 'Post'}
          </Button>
        </div>
      </form>
    </div>
  )
}

type RowProps = {
  comment: ListComment
  task: string | undefined
  canDelete: boolean
  deleting: boolean
  onDelete: () => void
}

function CommentRow({ comment, task, canDelete, deleting, onDelete }: RowProps) {
  const name = comment.author?.name ?? 'Deleted account'
  return (
    <li className="group flex gap-3">
      {comment.author ? (
        <Link to={`/u/${comment.author.id}`} className="shrink-0" aria-hidden tabIndex={-1}>
          <UserAvatar name={name} avatarUrl={comment.author.avatarUrl} className="size-8" />
        </Link>
      ) : (
        <UserAvatar name={name} avatarUrl={null} className="size-8" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
          {comment.author ? (
            <Link to={`/u/${comment.author.id}`} className="font-semibold hover:underline">
              {name}
            </Link>
          ) : (
            <span className="font-semibold text-muted-foreground">{name}</span>
          )}
          <time dateTime={comment.createdAt} className="text-xs text-muted-foreground" title={new Date(comment.createdAt).toLocaleString()}>
            {timeAgo(comment.createdAt)}
          </time>
        </div>
        {task && <p className="text-xs text-muted-foreground">on “{task}”</p>}
        <p className="mt-0.5 text-sm break-words whitespace-pre-wrap">{comment.text}</p>
      </div>
      {canDelete && (
        <Button
          variant="ghost"
          size="icon-sm"
          disabled={deleting}
          onClick={onDelete}
          aria-label={`Delete comment by ${name}`}
          title="Delete comment"
          className="shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100 max-sm:opacity-100"
        >
          <Trash2Icon />
        </Button>
      )}
    </li>
  )
}
