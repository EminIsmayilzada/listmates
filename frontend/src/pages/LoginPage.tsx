import { Navigate, useSearchParams } from 'react-router-dom'

import { FullPageMessage } from '@/components/auth/FullPageMessage'
import { LegalLinks } from '@/components/legal/LegalLinks'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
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

export function LoginPage() {
  const { user, isLoading } = useAuth()
  const [params] = useSearchParams()
  const errorCode = params.get('error')

  if (isLoading) return <FullPageMessage>Loading…</FullPageMessage>
  if (user) return <Navigate to="/lists" replace />

  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 p-4">
      <Card className="w-full max-w-sm">
        <CardContent className="flex flex-col items-center gap-5 py-4 text-center">
          <span className="grid size-12 place-items-center rounded-xl bg-teal text-2xl font-extrabold text-white" aria-hidden="true">
            L
          </span>
          <div className="space-y-2">
            <h1 className="text-2xl font-extrabold tracking-tight">ListMates</h1>
            <p className="text-muted-foreground">
              Lists you share with friends, so you actually finish them.
            </p>
          </div>

          {errorCode && (
            <p role="alert" className="w-full rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {ERROR_MESSAGES[errorCode] ?? 'Sign-in failed. Please try again.'}
            </p>
          )}

          {/* A real link: the browser goes to Google and comes back with the login cookie. */}
          <Button asChild size="lg" className="w-full">
            <a href={GOOGLE_LOGIN_URL}>
              <GoogleIcon />
              Sign in with Google
            </a>
          </Button>
          <p className="text-xs text-muted-foreground">
            We only get your name, email and picture. You can connect Google Calendar later in Settings.
          </p>
        </CardContent>
      </Card>
      <footer>
        <LegalLinks />
      </footer>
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
