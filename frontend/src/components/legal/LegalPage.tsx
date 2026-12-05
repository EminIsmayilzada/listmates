import { useEffect, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { LegalLinks } from './LegalLinks'

export const LAST_UPDATED = 'December 2026'
export const CONTACT_EMAIL = 'emin.ismayilzadaa@gmail.com'

/**
 * The frame of the public Privacy policy and Terms of service pages. They are outside RequireAuth
 * (src/App.tsx): Google's reviewers and visitors read them without signing in.
 */
export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} · ListMates`
    window.scrollTo(0, 0) // opened from the app footer, which is at the bottom of a long page
    return () => {
      document.title = 'ListMates'
    }
  }, [title])

  return (
    <div className="min-h-svh">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-3xl items-center gap-2 px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2 font-extrabold tracking-tight">
            <span className="grid size-8 place-items-center rounded-lg bg-teal text-white" aria-hidden="true">
              L
            </span>
            ListMates
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
        <article className="space-y-6 leading-relaxed">
          <div className="space-y-1">
            <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
            <p className="text-sm text-muted-foreground">Last updated: {LAST_UPDATED}</p>
          </div>
          {children}
        </article>
      </main>

      <footer className="border-t border-border py-6">
        <LegalLinks />
      </footer>
    </div>
  )
}

export function LegalSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  )
}

export function BulletList({ children }: { children: ReactNode }) {
  return <ul className="list-disc space-y-1.5 pl-6">{children}</ul>
}

export function ContactLink() {
  return (
    <a href={`mailto:${CONTACT_EMAIL}`} className="font-medium text-teal-dark underline">
      {CONTACT_EMAIL}
    </a>
  )
}

export function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="font-medium text-teal-dark underline">
      {children}
    </a>
  )
}
