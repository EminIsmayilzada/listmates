import { useQuery } from '@tanstack/react-query'
import { SearchIcon, UsersRoundIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { PageHeader } from '@/components/layout/PageHeader'
import { PersonRow } from '@/components/people/PersonRow'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'
import { MAX_SEARCH_LENGTH, searchKey, searchPeople } from '@/lib/users'

/** /search?q=: find people by name (GET /users?search=). The nav search box opens this page. */
export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const urlText = params.get('q') ?? ''
  const [text, setText] = useState(urlText)
  const query = useDebouncedValue(text.trim())

  // A new search from the nav box while this page is open. Not our own ?q= update below, which
  // would drop a trailing space while you are still typing "Leyla H".
  const [seenUrlText, setSeenUrlText] = useState(urlText)
  if (urlText !== seenUrlText) {
    setSeenUrlText(urlText)
    if (text.trim() !== urlText.trim()) setText(urlText)
  }

  // Keep ?q= in step with what is typed, so the page can be refreshed or shared.
  useEffect(() => {
    if (query !== urlText.trim()) setParams(query ? { q: query } : {}, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query])

  const results = useQuery({
    queryKey: searchKey(query),
    queryFn: () => searchPeople(query),
    enabled: query.length > 0,
    staleTime: 30_000,
  })

  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader title="Search people" description="Find friends by name and follow them." width="max-w-2xl" />
      <div className="relative">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          value={text}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(event) => setText(event.target.value)}
          placeholder="Type a name"
          aria-label="Search people by name"
          className="h-11 bg-card pl-9 text-base"
          autoFocus
        />
      </div>

      <Card>
        <CardContent>
          {!query && (
            <EmptyState text="Find friends by name, open their profiles and follow them." />
          )}
          {query && results.isPending && (
            <div className="space-y-3" aria-label="Searching">
              {[0, 1, 2].map((n) => (
                <Skeleton key={n} className="h-10" />
              ))}
            </div>
          )}
          {results.isError && <p className="text-sm text-destructive">Couldn’t search: {results.error.message}</p>}
          {query && results.data?.length === 0 && <EmptyState text={`No one called “${query}”.`} />}
          {query && results.data && results.data.length > 0 && (
            <>
              <p className="mb-2 text-sm text-muted-foreground" aria-live="polite">
                {results.data.length} {results.data.length === 1 ? 'person' : 'people'}
              </p>
              <ul className="-mx-3">
                {results.data.map((person) => (
                  <li key={person.id}>
                    <PersonRow person={person} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </CardContent>
      </Card>
    </section>
  )
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="flex flex-col items-center gap-2 py-6 text-center">
      <UsersRoundIcon className="size-7 text-teal" />
      <p className="text-sm text-muted-foreground">{text}</p>
    </div>
  )
}
