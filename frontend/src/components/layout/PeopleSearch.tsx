import { SearchIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

// People search in the nav. For now it only opens the /search page;
// the results (GET /api/v1/users?search=) come with issue #6.
export function PeopleSearch() {
  const [query, setQuery] = useState('')
  const navigate = useNavigate()

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const q = query.trim()
    navigate(q ? `/search?q=${encodeURIComponent(q)}` : '/search')
  }

  return (
    <>
      <form onSubmit={handleSubmit} role="search" className="relative hidden md:block">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search people"
          aria-label="Search people"
          className="h-9 w-48 pl-8 lg:w-40 xl:w-56"
        />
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
