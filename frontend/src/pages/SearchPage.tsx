import { useSearchParams } from 'react-router-dom'

import { PlaceholderPage } from './PlaceholderPage'

export function SearchPage() {
  const [params] = useSearchParams()
  const q = params.get('q')

  return (
    <PlaceholderPage title="Search people" description="Find friends by name and open their profiles." issue="#6">
      {q && <p className="text-sm">You searched for “{q}”.</p>}
    </PlaceholderPage>
  )
}
