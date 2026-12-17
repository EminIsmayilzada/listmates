import { useQuery } from '@tanstack/react-query'
import { SearchIcon } from 'lucide-react'
import { useState, type FocusEvent, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { PersonRow } from '@/components/people/PersonRow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'
import { MAX_SEARCH_LENGTH, searchKey, searchPeople } from '@/lib/users'

const NAV_RESULTS = 5

// People search in the nav: results appear under the box as you type (GET /users?search=);
// Enter or "See all" opens the /search page.
export function PeopleSearch() {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const query = useDebouncedValue(text.trim())

  const results = useQuery({
    queryKey: searchKey(query),
    queryFn: () => searchPeople(query),
    enabled: open && query.length > 0,
    staleTime: 30_000,
  })

  function close() {
    setOpen(false)
    setText('')
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const q = text.trim()
    close()
    navigate(q ? `/search?q=${encodeURIComponent(q)}` : '/search')
  }

  // Close when focus leaves the box and its results (not when moving from the box to a result).
  function handleBlur(event: FocusEvent<HTMLFormElement>) {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLFormElement>) {
    if (event.key === 'Escape') {
      setOpen(false)
      ;(document.activeElement as HTMLElement | null)?.blur()
    }
  }

  const showResults = open && query.length > 0
  const found = results.data ?? []

  return (
    <>
      <form
        onSubmit={handleSubmit}
        onBlur={handleBlur}
        onKeyDown={handleKeyDown}
        role="search"
        className="relative hidden md:block"
      >
        <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          value={text}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(event) => {
            setText(event.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          placeholder="Search people"
          aria-label="Search people"
          aria-expanded={showResults}
          aria-controls="people-search-results"
          className="h-9 w-48 pl-8 lg:w-40 xl:w-56"
        />
        {showResults && (
          <div
            id="people-search-results"
            className="absolute top-full right-0 z-50 mt-1 w-72 rounded-lg bg-popover p-1.5 text-popover-foreground shadow-[0_4px_16px_rgb(11_18_32/0.08)] ring-1 ring-input"
          >
            {results.isPending && <p className="px-3 py-2 text-sm text-muted-foreground">Searching…</p>}
            {results.isError && <p className="px-3 py-2 text-sm text-destructive">{results.error.message}</p>}
            {results.isSuccess && found.length === 0 && (
              <p className="px-3 py-2 text-sm text-muted-foreground">No one called “{query}”.</p>
            )}
            {found.length > 0 && (
              <ul>
                {found.slice(0, NAV_RESULTS).map((person) => (
                  <li key={person.id}>
                    <PersonRow person={person} onOpen={close} />
                  </li>
                ))}
              </ul>
            )}
            {found.length > NAV_RESULTS && (
              <Link
                to={`/search?q=${encodeURIComponent(query)}`}
                onClick={close}
                className="block rounded-md px-3 py-2 text-sm font-medium text-teal-dark hover:bg-muted focus-visible:bg-muted"
              >
                See all {found.length} results
              </Link>
            )}
          </div>
        )}
      </form>
      {/* Phones: an icon that opens the search page */}
      <Button variant="ghost" size="icon" className="md:hidden" asChild>
        <Link to="/search" aria-label="Search people">
          <SearchIcon />
        </Link>
      </Button>
    </>
  )
}
