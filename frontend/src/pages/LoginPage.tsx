import { CheckIcon } from 'lucide-react'
import { Navigate, useSearchParams } from 'react-router-dom'

import { FullPageMessage } from '@/components/auth/FullPageMessage'
import { Logo } from '@/components/layout/Logo'
import { LegalLinks } from '@/components/legal/LegalLinks'
import { Button } from '@/components/ui/button'
import { GOOGLE_LOGIN_URL, useAuth } from '@/hooks/useAuth'

// The backend sends failed sign-ins to /login?error=<reason> (backend/app/routes/auth.py).
const ERROR_MESSAGES: Record<string, string> = {
  access_denied: 'You cancelled the Google sign-in. Try again when you are ready.',
  invalid_state: 'The sign-in link expired or was opened twice. Please try again.',
  google_failed: "Google didn't accept the sign-in. Please try again.",
  google_error: 'Google reported a problem. Please try again.',
  email_not_verified: 'Your Google email address is not verified yet.',
  not_configured: 'Google sign-in is not set up on this server yet.',
}

const FEATURES = [
  'Share lists with friends, or keep them to yourself',
  'Nudge each other to get things done',
  'A daily puzzle and a monthly report',
]

/**
 * The sign-in page (frontend/DESIGN.md step 5): a teal half with the name and what ListMates is,
 * and a white half with the Google sign-in. On a phone the teal half sits on top.
 */
export function LoginPage() {
  const { user, isLoading } = useAuth()
  const [params] = useSearchParams()
  const errorCode = params.get('error')

  if (isLoading) return <FullPageMessage>Loading…</FullPageMessage>
  if (user) return <Navigate to="/lists" replace />

  return (
    <main className="grid min-h-svh grid-rows-[auto_1fr] lg:grid-cols-[1.15fr_1fr] lg:grid-rows-none">
      <section className="relative flex flex-col overflow-hidden bg-teal px-6 py-8 text-white sm:px-10 sm:py-10 lg:px-14 lg:py-12">
        {/* Decoration only: a faint ring and a coral circle */}
        <span
          className="pointer-events-none absolute -top-24 -right-24 size-72 rounded-full border-[40px] border-white/15 sm:size-96 sm:border-[52px]"
          aria-hidden="true"
        />
        <span
          className="pointer-events-none absolute -bottom-20 -left-16 hidden size-56 rounded-full bg-coral-bright lg:block"
          aria-hidden="true"
        />

        {/* On a phone the big title right below is enough */}
        <Logo onTeal className="relative hidden lg:flex" />

        <div className="relative lg:my-auto lg:pb-16">
          <h1 className="text-[44px] leading-none font-bold tracking-[-0.04em] sm:text-[64px] lg:text-[80px]">
            ListMates<span className="text-coral-bright" aria-hidden="true">.</span>
          </h1>
          <p className="mt-4 max-w-md text-lg leading-snug font-semibold sm:text-xl">
            Lists you share with friends, so you actually{' '}
            <span className="rounded-[4px] bg-coral px-1.5 whitespace-nowrap">finish them</span>.
          </p>
          <ul className="mt-6 hidden space-y-2.5 sm:block">
            {FEATURES.map((feature) => (
              <li key={feature} className="flex items-center gap-2.5 font-medium">
                <span className="grid size-5 shrink-0 place-items-center rounded-[4px] bg-white text-teal" aria-hidden="true">
                  <CheckIcon className="size-3.5" strokeWidth={3} />
                </span>
                {feature}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="flex flex-col px-6 py-10 sm:px-10">
        <div className="mx-auto w-full max-w-sm space-y-6 lg:my-auto">
          <div className="space-y-1.5">
            <h2 className="text-[28px] leading-tight font-bold tracking-[-0.03em]">Sign in</h2>
            <p className="text-muted-foreground">Use your Google account. New here? This makes your account too.</p>
          </div>

          {errorCode && (
            <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {ERROR_MESSAGES[errorCode] ?? 'Sign-in failed. Please try again.'}
            </p>
          )}

          {/* A real link: the browser goes to Google and comes back with the login cookie. */}
          <Button asChild size="lg" className="h-11 w-full text-base">
            <a href={GOOGLE_LOGIN_URL}>
              <GoogleIcon />
              Sign in with Google
            </a>
          </Button>
          <p className="text-xs text-muted-foreground">
            We only get your name, email and picture. You can connect Google Calendar later in Settings.
          </p>
        </div>
        <footer className="mt-auto pt-10 lg:mt-0">
          <LegalLinks />
        </footer>
      </section>
    </main>
  )
}

function GoogleIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4">
      <path fill="#fff" d="M21.35 11.1H12v2.98h5.35c-.23 1.4-1.66 4.1-5.35 4.1-3.22 0-5.85-2.66-5.85-5.95S8.78 6.28 12 6.28c1.83 0 3.06.78 3.76 1.45l2.56-2.47C16.68 3.74 14.55 2.8 12 2.8 6.92 2.8 2.8 6.92 2.8 12s4.12 9.2 9.2 9.2c5.31 0 8.83-3.73 8.83-8.99 0-.6-.07-1.06-.15-1.51z" />
    </svg>
  )
}
