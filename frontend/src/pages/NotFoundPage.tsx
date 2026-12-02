import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'

export function NotFoundPage() {
  return (
    <section className="flex flex-col items-center gap-4 py-16 text-center">
      <h1 className="text-3xl font-bold tracking-tight">Page not found</h1>
      <p className="text-muted-foreground">This page doesn't exist, or it was moved.</p>
      <Button asChild>
        <Link to="/lists">Go to My lists</Link>
      </Button>
    </section>
  )
}
