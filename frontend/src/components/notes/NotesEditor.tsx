import '@blocknote/mantine/style.css'
import './notes-editor.css'

import { BlockNoteSchema, defaultBlockSpecs, type Block } from '@blocknote/core'
import { BlockNoteView } from '@blocknote/mantine'
import { useCreateBlockNote } from '@blocknote/react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/lib/errors'
import { uploadFile } from '@/lib/files'
import { listKey, saveNotes } from '@/lib/lists'
import type { TodoList } from '@/lib/types'

// Text, headings, lists, checklists, quotes, code, links, images and files (PDFs).
// The backend only takes images and PDFs, so video, audio and tables stay out.
const { video: _video, audio: _audio, table: _table, ...blockSpecs } = defaultBlockSpecs
const schema = BlockNoteSchema.create({ blockSpecs })

/** BlockNote's upload hook: POST /files, then the block shows the returned URL. */
async function uploadToServer(file: File): Promise<string> {
  try {
    const uploaded = await uploadFile(file)
    return uploaded.url
  } catch (error) {
    toast.error(errorMessage(error, `Couldn't upload "${file.name}". Please try again.`))
    throw error // BlockNote then shows "upload failed" in its panel
  }
}

const AUTOSAVE_DELAY_MS = 1000

type SaveState = 'idle' | 'saving' | 'saved' | 'error'

type Props = {
  listId: string
  initialNotes: unknown[]
  editable: boolean
}

/** The list's notes. Saves itself 1 s after you stop typing, and when you leave the page. */
export function NotesEditor({ listId, initialNotes, editable }: Props) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<SaveState>('idle')
  const timer = useRef<number | undefined>(undefined)
  const pending = useRef(false)

  const editor = useCreateBlockNote({
    schema,
    initialContent: initialNotes.length > 0 ? (initialNotes as Block[]) : undefined,
    uploadFile: uploadToServer,
  })

  // BlockNote shows a file block (a PDF) as its name only; clicking the name opens the file in a new tab.
  function openFileOnClick(event: MouseEvent<HTMLDivElement>) {
    const target = event.target as HTMLElement
    if (!target.closest('[data-content-type="file"] .bn-file-name-with-icon')) return
    const blockId = target.closest('[data-id]')?.getAttribute('data-id')
    const block = blockId ? editor.getBlock(blockId) : undefined
    const url = block?.type === 'file' ? block.props.url : ''
    if (!url) return
    event.preventDefault()
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  async function save(options?: { keepalive?: boolean }) {
    window.clearTimeout(timer.current)
    if (!pending.current) return
    pending.current = false
    setState('saving')
    try {
      const saved = await saveNotes(listId, editor.document, options)
      queryClient.setQueryData<TodoList>(listKey(listId), (list) => list && { ...list, notes: saved.notes })
      setState(pending.current ? 'saving' : 'saved')
    } catch {
      pending.current = true // try again with the next change
      setState('error')
    }
  }

  function handleChange() {
    if (!editable) return
    pending.current = true
    setState('saving')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => void save(), AUTOSAVE_DELAY_MS)
  }

  // Leaving the page or closing the tab: send what is not saved yet.
  useEffect(() => {
    const flush = () => void save({ keepalive: true })
    window.addEventListener('pagehide', flush)
    return () => {
      window.removeEventListener('pagehide', flush)
      flush()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listId])

  return (
    <div className="space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">Notes</h2>
        {editable && (
          <span className="text-xs text-muted-foreground" aria-live="polite">
            {state === 'idle' && 'Type / for headings, checklists, images and files'}
            {state === 'saving' && 'Saving…'}
            {state === 'saved' && 'Saved'}
            {state === 'error' && <span className="text-destructive">Not saved. Keep typing to retry.</span>}
          </span>
        )}
      </div>
      <div className="min-h-24" onClick={openFileOnClick}>
        <BlockNoteView editor={editor} editable={editable} theme="light" onChange={handleChange} />
      </div>
    </div>
  )
}
