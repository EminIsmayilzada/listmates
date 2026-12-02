import type { ReactNode } from 'react'

import { Card, CardContent } from '@/components/ui/card'

type PlaceholderPageProps = {
  title: string
  description: string
  /** GitHub issue that builds this page, e.g. "#7". */
  issue?: string
  children?: ReactNode
}

// Stand-in for pages that later issues build.
export function PlaceholderPage({ title, description, issue, children }: PlaceholderPageProps) {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
      <Card>
        <CardContent className="space-y-2">
          <p className="text-muted-foreground">{description}</p>
          {issue && <p className="text-sm text-muted-foreground">Coming in issue {issue}.</p>}
          {children}
        </CardContent>
      </Card>
    </section>
  )
}
